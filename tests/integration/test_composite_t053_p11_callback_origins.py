"""Owner regressions: remaining callback origin admission and signed card expiry."""
import asyncio
import hashlib
import hmac
import json
from types import SimpleNamespace

import httpx
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _call, _load_miniapp
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_t053_p05_receipt_origins import TARGETS, CANARY, USER, seed_origin
from tests.integration.test_composite_miniapp_retrieval_guards import dump
from tests.integration import test_composite_card_expiry_finding3 as f3

SECRET = "synthetic-p11-callback-secret"
CASES = [(route, target, mode, representation)
         for route in ("noapay", "ipn", "sms", "status") for target in TARGETS
         for mode in ("origin_order", "origin_product", "legacy", "foreign_origin", "premigration")
         for representation in ("dict", "sqlite")]


@pytest.mark.parametrize("route,target,mode,representation", CASES,
                         ids=["-".join(c) for c in CASES])
def test_callback_origin_admission(tmp_path, tmp_path_factory, monkeypatch, caplog,
                                   route, target, mode, representation):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, mode)
    try:
        monkeypatch.setattr(server, "main_db", db)
        events = []
        if route == "noapay":
            iid = db.create_noapay_invoice("synthetic-p11-token", "order", oid, USER, 50000, 1)
            db.set_setting("noapay_webhook_secret", SECRET)
        elif route == "ipn":
            iid = db.create_extra_invoice("nowpayments", "order", oid, USER, 50000, order_number="synthetic-p11-number")
            db.set_setting("nowpayments_ipn_secret", SECRET)
        else:
            card = db.create_card_to_card_card("synthetic-p11-card", "Synthetic", "Synthetic")
            iid = db.create_card_to_card_invoice(card, "order", oid, USER, 50000, 50023, "2099-01-01T00:00:00")
            db.set_setting("card_to_card_sms_webhook_token", SECRET)
            db.set_setting("card_to_card_sms_amount_unit", "toman")
        for name in ("get_order", "get_noapay_invoice_by_token", "get_extra_invoice_by_order_number", "get_card_to_card_invoice"):
            original = getattr(db, name)
            def read(*a, _o=original, **kw):
                row = _o(*a, **kw)
                return as_row(dict(row), representation) if row is not None else None
            monkeypatch.setattr(db, name, read)
        for name in ("add_or_update_user", "expire_stale_card_to_card_invoices", "log_webhook_event", "merge_extra_invoice_meta"):
            original = getattr(database.Database, name)
            def observe(self, *a, _n=name, _o=original, **kw):
                events.append((_n,))
                return _o(self, *a, **kw)
            monkeypatch.setattr(database.Database, name, observe)
        async def verify(d, row):
            assert d is db and row["id"] == iid and row["ref_id"] == oid
            events.append(("verify",))
            return "verified_now"
        monkeypatch.setattr(server.noapay_payment, "try_verify_and_finalize", verify)
        original_match = server.card_to_card_payment.match_and_complete
        def match(*a, **kw):
            events.append(("match",))
            return original_match(*a, **kw)
        monkeypatch.setattr(server.card_to_card_payment, "match_and_complete", match)
        async def complete(d, tenant, row):
            assert d is db and row["id"] == iid and row["ref_id"] == oid
            events.append(("complete",))
        monkeypatch.setattr(server, "_complete_generic_gateway_payment", complete)
        before = dump(db)
        if route == "status":
            code, result = _call(server, "GET", f"/api/card-auto-invoice/{iid}/status", token=MAIN_TOKEN, tg_id=USER)
        else:
            body = ({"invoice_token": "synthetic-p11-token"} if route == "noapay" else
                    {"order_id": "synthetic-p11-number", "payment_id": "synthetic-payment", "payment_status": "finished"} if route == "ipn" else
                    {"matched_amount": "50023", "sender": "synthetic-bank", "body": "deposit", "device_id": "synthetic-device"})
            raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            headers = ({"X-Starbot-Signature": hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()} if route == "noapay" else
                       {"x-nowpayments-sig": hmac.new(SECRET.encode(), raw, hashlib.sha512).hexdigest()} if route == "ipn" else
                       {"X-Webhook-Token": SECRET})
            endpoint = {"noapay": "noapay", "ipn": "nowpayments", "sms": "sms-forwarder"}[route]
            async def invoke():
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False), base_url="http://miniapp.test") as client:
                    return await client.post(f"/api/webhooks/{endpoint}", content=raw, headers=headers)
            response = asyncio.run(invoke())
            code, result = response.status_code, response.json() if "application/json" in response.headers.get("content-type", "") else response.text
        if mode in ("origin_order", "origin_product"):
            assert code == 403 and "composite" in str(result).lower(), "origin-only refusal at the public entry"
            assert events == [], "admit before auth, expiry, verify, match, payment, log or completion"
            assert dump(db) == before, "protected callback preserves all SQL rows and sequence bytes"
            assert SECRET not in str(result) + caplog.text and CANARY not in str(result) + caplog.text
        else:
            assert code == 200, (route, result)
            names = [e[0] for e in events]
            assert names == {"noapay": ["verify", "log_webhook_event", "complete"], "ipn": ["merge_extra_invoice_meta"],
                             "sms": ["match", "expire_stale_card_to_card_invoices", "log_webhook_event", "complete"],
                             "status": ["add_or_update_user", "expire_stale_card_to_card_invoices"]}[route]
            if route == "status":
                assert result == {"status": "pending", "amount_toman": 50023}
            elif route == "ipn":
                assert json.loads(db.get_extra_invoice(iid)["meta"])["payment_id"] == "synthetic-payment"
            elif route == "sms":
                assert db.get_card_to_card_invoice(iid)["status"] == "completed"
    finally:
        db.close()


@pytest.mark.parametrize("target", TARGETS)
def test_noapay_recheck_after_provider_await(tmp_path, tmp_path_factory, monkeypatch, target):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, "legacy")
    try:
        iid = db.create_noapay_invoice("synthetic-race-token", "order", oid, USER, 50000, 1)
        db.set_setting("noapay_webhook_secret", SECRET)
        events = []
        async def verify(d, row):
            events.append("verify")
            with d._get_conn() as conn:
                conn.execute("UPDATE orders SET service_kind='composite' WHERE id!=?", (oid,))
            return "verified_now"
        monkeypatch.setattr(server.noapay_payment, "try_verify_and_finalize", verify)
        monkeypatch.setattr(db, "log_webhook_event", lambda **kw: events.append("log"))
        async def complete(*a):
            events.append("complete")
        monkeypatch.setattr(server, "_complete_generic_gateway_payment", complete)
        raw = json.dumps({"invoice_token": "synthetic-race-token"}).encode()
        async def body():
            return raw
        request = SimpleNamespace(body=body, headers={"X-Starbot-Signature": hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()})
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as caught:
            asyncio.run(server.api_noapay_webhook(request, SimpleNamespace(db=db)))
        assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
        assert events == ["verify"], "provider await recheck before logging or completion"
        assert db.get_noapay_invoice(iid)["status"] == "new" and db.get_order(oid)["status"] == "pending"
    finally:
        db.close()


@pytest.mark.parametrize("mode", ["secondary_composite", "multi_legacy", "nonfixed_secondary", "wallet_collision", "premigration"])
@pytest.mark.parametrize("interleave", ["same_conn", "external_conn"])
def test_signed_ordinary_status_finding3(tmp_path, tmp_path_factory, monkeypatch, caplog, mode, interleave):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    migrated = mode != "premigration"
    db, path = f3._open_db(tmp_path, monkeypatch, migrated=migrated)
    try:
        ids = f3._seed_finding3_fixture(db, migrated=migrated, secondary_mode="secondary_composite" if not migrated else mode, leg_stale=True)
        monkeypatch.setattr(server, "main_db", db)
        before = f3._invoices(db)
        state = f3._install_toctou_hook(db, path, monkeypatch, ids["late_target"], interleave=interleave)
        code, result = _call(server, "GET", f'/api/card-auto-invoice/{ids["ord_caller"]}/status', token=MAIN_TOKEN, tg_id=f3.USER_LEG)
        assert (code, result) == (200, {"status": "manual_review", "amount_toman": 1023})
        expected = {k: dict(v) for k, v in before.items()}
        expected[ids["ord_caller"]].update(status="manual_review", updated_at=f3.NOW)
        expected[ids["ord_stale"]].update(status="manual_review", updated_at=f3.NOW)
        if mode != "secondary_composite":
            expected[ids["static_target"]].update(status="manual_review", updated_at=f3.NOW)
        if state["done"]:
            expected[ids["late_target"]]["expires_at"] = f3.PAST
        assert f3._invoices(db) == expected, "ordinary signed status preserves protected other-owner status and updated_at through enumeration race"
        assert state["done"] if interleave == "same_conn" else state["done"] or state["locked"]
        assert f3.SECRET_CARD not in caplog.text and f3.SECRET_PROD not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("boundary", ["noapay_invoice_marked", "noapay_invoice_disappears", "noapay_error_result", "sms_origin_after_match", "sms_origin_before_match", "status_origin_after_expiry"])
def test_callback_fresh_metadata_boundaries(tmp_path, tmp_path_factory, monkeypatch, boundary, representation):
    """Explicit handoffs exercise fresh guards independently of downstream defenses."""
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, "bank_reverse", "legacy")
    try:
        monkeypatch.setattr(server, "main_db", db)
        events = []
        def mark_origin():
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET service_kind='composite' WHERE id!=?", (oid,))
        if boundary.startswith("noapay"):
            iid = db.create_noapay_invoice("synthetic-fresh-token", "order", oid, USER, 50000, 1)
            with db._get_conn() as conn:
                conn.execute("ALTER TABLE noapay_invoices ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
            db.set_setting("noapay_webhook_secret", SECRET)
            async def verify(d, row):
                assert d is db and row["id"] == iid
                events.append("verify")
                with d._get_conn() as conn:
                    if boundary.endswith("marked"):
                        conn.execute("UPDATE noapay_invoices SET service_kind='composite' WHERE id=?", (iid,))
                    elif boundary.endswith("disappears"):
                        conn.execute("DELETE FROM noapay_invoices WHERE id=?", (iid,))
                return "error:composite_unsupported" if boundary.endswith("result") else "verified_now"
            monkeypatch.setattr(server.noapay_payment, "try_verify_and_finalize", verify)
            getter = db.get_noapay_invoice_by_token
            monkeypatch.setattr(db, "get_noapay_invoice_by_token", lambda token: as_row(dict(row), representation) if (row := getter(token)) is not None else None)
            raw = json.dumps({"invoice_token": "synthetic-fresh-token"}).encode()
            async def body():
                return raw
            request = SimpleNamespace(body=body, headers={"X-Starbot-Signature": hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()})
            invoke = lambda: asyncio.run(server.api_noapay_webhook(request, SimpleNamespace(db=db)))
        else:
            card = db.create_card_to_card_card("synthetic-fresh-card", "Synthetic", "Synthetic")
            iid = db.create_card_to_card_invoice(card, "order", oid, USER, 50000, 50023, "2099-01-01T00:00:00")
            if boundary.startswith("sms"):
                db.set_setting("card_to_card_sms_webhook_token", SECRET)
                db.set_setting("card_to_card_sms_amount_unit", "toman")
                original = server.card_to_card_payment.match_and_complete
                def match(*a, **kw):
                    events.append("match")
                    if boundary == "sms_origin_before_match":
                        mark_origin()
                    row = original(*a, **kw)
                    if boundary == "sms_origin_after_match":
                        mark_origin()
                    return as_row(dict(row), representation)
                monkeypatch.setattr(server.card_to_card_payment, "match_and_complete", match)
                async def body():
                    return json.dumps({"matched_amount": "50023"}).encode()
                request = SimpleNamespace(body=body)
                invoke = lambda: asyncio.run(server.api_sms_forwarder_webhook(request, SimpleNamespace(db=db), SECRET))
            else:
                original = db.expire_stale_card_to_card_invoices
                def expire():
                    original()
                    events.append("expire")
                    mark_origin()
                monkeypatch.setattr(db, "expire_stale_card_to_card_invoices", expire)
                invoke = lambda: server.api_card_auto_invoice_status(iid, (USER, db, SimpleNamespace(db=db)))
        monkeypatch.setattr(db, "log_webhook_event", lambda **kw: events.append("log"))
        async def complete(*a):
            events.append("complete")
            if boundary.endswith("disappears"):
                assert a[-1] is None, "preserve native Noapay disappeared-row handoff"
        monkeypatch.setattr(server, "_complete_generic_gateway_payment", complete)
        if boundary.endswith("disappears"):
            assert invoke() == {"status": "ok"} and events == ["verify", "log", "complete"]
        else:
            from fastapi import HTTPException
            with pytest.raises(HTTPException) as caught:
                invoke()
            assert caught.value.status_code == 403 and "composite" in caught.value.detail.lower()
            assert events == (["match"] if boundary.startswith("sms") else ["expire"] if boundary.startswith("status") else ["verify"]), "fresh admission before subsequent log/handoff/publication"
    finally:
        db.close()
