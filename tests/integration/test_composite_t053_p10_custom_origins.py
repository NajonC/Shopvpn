"""Custom callbacks and shared completion admit the selected owned origin before effects."""
import asyncio
import hashlib
import hmac
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _load_miniapp
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_t053_p05_receipt_origins import TARGETS, CANARY, USER, seed_origin
from tests.integration.test_composite_miniapp_retrieval_guards import dump

TXN = "synthetic-t053-custom-origin"
CONFIG = {
    "credentials": {"secret": "synthetic-origin-key"},
    "webhook_auth": {"mode": "hmac_sha256", "header_name": "X-Signature", "secret_field": "secret"},
    "webhook_mapping": {"txn_id_path": "body.txn", "status_path": "body.status", "success_values": ["paid"], "amount_path": "body.amount"},
    "verify_enabled": True,
    "verify_request": {"url": "https://synthetic.invalid/verify", "body": {"amount": "{amount}"}},
    "verify_response": {"status_path": "state", "success_values": ["paid"], "amount_path": "amount"},
}
ENTRIES = ["webhook", "return", "custom", "generic"]
CASES = [(entry, target, mode, representation, initial)
         for entry in ENTRIES for target in TARGETS
         for mode in ["origin_order", "origin_product", "legacy", "foreign_origin", "premigration"]
         for representation in ["dict", "sqlite"] for initial in ["pending", "completed"]]


def setup_case(tmp_path, tmp_path_factory, monkeypatch, target, mode, representation, initial, collision=False):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, mode)
    if collision:
        other_gid = db.create_custom_gateway("other", "Other", CONFIG, enabled=True)
        db.create_custom_gateway_invoice(other_gid, TXN, "wallet_topup", oid, USER, 7)
    gid = db.create_custom_gateway("origin", "Synthetic origin", CONFIG, enabled=True)
    iid = db.create_custom_gateway_invoice(gid, TXN, "order", oid, USER, 50000)
    db.update_custom_gateway_invoice_status(iid, initial)
    events = []
    for name in ["log_webhook_event", "update_custom_gateway_invoice_status", "claim_order", "approve_renewal_order"]:
        original = getattr(db, name)
        def call(*args, _name=name, _original=original, **kwargs):
            events.append(_name)
            return _original(*args, **kwargs)
        monkeypatch.setattr(db, name, call)
    for name in ["get_order", "get_custom_gateway_invoice_by_txn", "get_custom_gateway_invoice"]:
        original = getattr(db, name)
        def read(*args, _original=original, **kwargs):
            row = _original(*args, **kwargs)
            return as_row(dict(row), representation) if row is not None else None
        monkeypatch.setattr(db, name, read)
    auth = database.Database.add_or_update_user
    def upsert(self, *args, **kwargs):
        events.append("auth")
        return auth(self, *args, **kwargs)
    monkeypatch.setattr(database.Database, "add_or_update_user", upsert)
    async def renew(db_arg, order):
        assert db_arg is db and (order["id"], order["user_id"]) == (oid, USER)
        events.append("renew")
        return "synthetic renewal complete"
    monkeypatch.setattr(server, "execute_renewal", renew)
    class Session:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def post(self, url, json):
            events.append("notify")
            assert url == f"https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage"
            assert json == {"chat_id": USER, "text": "synthetic renewal complete"}
    monkeypatch.setattr(server.aiohttp, "ClientSession", Session)
    compute = server.custom_gateway_payment.compute_send_amount
    async def amount(*args):
        events.append("compute")
        return await compute(*args)
    monkeypatch.setattr(server.custom_gateway_payment, "compute_send_amount", amount)
    async def remote(*args, **kwargs):
        events.append("verify")
        return {"state": "paid", "amount": 50000}
    monkeypatch.setattr(server.payment_engine, "_http_request", remote)
    tenant = SimpleNamespace(db=db, bot_token=MAIN_TOKEN, tenant_id="")
    return server, db, oid, gid, iid, events, tenant


def invoke(server, db, tenant, entry):
    if entry in ["custom", "generic"]:
        fn = server._complete_custom_gateway_payment if entry == "custom" else server._complete_generic_gateway_payment
        return asyncio.run(fn(db, tenant, db.get_custom_gateway_invoice_by_txn(1, TXN)))
    if entry == "return":
        return asyncio.run(server.api_custom_gateway_return("origin", SimpleNamespace(query_params={}), TXN, tenant))
    payload = json.dumps({"txn": TXN, "status": "paid", "amount": 50000}).encode()
    signature = hmac.new(b"synthetic-origin-key", payload, hashlib.sha256).hexdigest()
    async def body():
        return payload
    request = SimpleNamespace(body=body, query_params={}, headers={"X-Signature": signature})
    return asyncio.run(server.api_custom_gateway_webhook("origin", request, tenant))


@pytest.mark.parametrize("entry,target,mode,representation,initial", CASES,
                         ids=["-".join(case) for case in CASES])
def test_custom_origin_admission(tmp_path, tmp_path_factory, monkeypatch, caplog,
                                 entry, target, mode, representation, initial):
    server, db, oid, gid, iid, events, tenant = setup_case(
        tmp_path, tmp_path_factory, monkeypatch, target, mode, representation, initial)
    try:
        assert gid == 1
        before = dump(db)
        protected = mode in ["origin_order", "origin_product"]
        for attempt in range(2):
            events.clear()
            if protected:
                with pytest.raises(HTTPException) as caught:
                    invoke(server, db, tenant, entry)
                assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
                assert events == [], "selected originating purchase admission precedes all verification/payment/log/claim/auth effects"
                assert dump(db) == before, "refusal preserves every SQL row and sqlite_sequence"
                assert CANARY not in str(caught.value) + caplog.text
            else:
                result = invoke(server, db, tenant, entry)
                effects = ["claim_order", "renew", "approve_renewal_order", "notify"]
                dispatch = attempt == 0 and (entry == "generic" or initial != "completed")
                expected = (["log_webhook_event"] if entry == "webhook" else ["compute", "verify"] if entry == "return" else [])
                expected += (["update_custom_gateway_invoice_status"] if dispatch and entry != "generic" else [])
                expected += effects if dispatch else []
                assert events == expected, "retain exact native verification/status/claim/renewal/notification/repeat order"
                if entry == "webhook":
                    assert result == {"status": "ok"}
                elif entry == "return":
                    assert result.status_code == 200 and "پرداخت شما تایید شد" in result.body.decode()
                else:
                    assert result is None
                assert db.get_order(oid)["status"] == ("approved" if entry == "generic" or initial != "completed" else "pending")
                assert db.get_custom_gateway_invoice(iid)["status"] == (initial if entry == "generic" else "completed")
                assert db.get_wallet_credit(USER) == 0
    finally:
        db.close()


INTERLEAVINGS = ["origin_during_compute", "origin_during_verify", "invoice_during_verify", "invoice_disappears", "origin_failed_verify", "origin_low_verify", "origin_error_verify"]


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("mode", INTERLEAVINGS)
def test_return_origin_interleavings(tmp_path, tmp_path_factory, monkeypatch, caplog, target, representation, mode):
    server, db, oid, gid, iid, events, tenant = setup_case(
        tmp_path, tmp_path_factory, monkeypatch, target, "legacy", representation, "pending")
    try:
        if mode == "invoice_during_verify":
            with db._get_conn() as conn:
                conn.execute("ALTER TABLE custom_gateway_invoices ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
        def mark_origin():
            with db._get_conn() as conn:
                if target.startswith("bank"):
                    conn.execute("UPDATE orders SET service_kind='composite' WHERE id!=?", (oid,))
                else:
                    conn.execute("UPDATE orders SET service_kind='composite' WHERE id=(SELECT order_id FROM custom_configs WHERE id=(SELECT renewal_target_id FROM orders WHERE id=?))", (oid,))
        compute = server.custom_gateway_payment.compute_send_amount
        async def amount(*args):
            result = await compute(*args)
            if mode == "origin_during_compute":
                mark_origin()
            return result
        monkeypatch.setattr(server.custom_gateway_payment, "compute_send_amount", amount)
        async def remote(*args, **kwargs):
            events.append("verify")
            if mode == "invoice_during_verify":
                with db._get_conn() as conn:
                    conn.execute("UPDATE custom_gateway_invoices SET service_kind='composite' WHERE id=?", (iid,))
            elif mode == "invoice_disappears":
                with db._get_conn() as conn:
                    conn.execute("DELETE FROM custom_gateway_invoices WHERE id=?", (iid,))
            else:
                mark_origin()
            if mode == "origin_error_verify":
                raise server.payment_engine.PaymentEngineError("synthetic verify error")
            return {"state": "failed" if mode == "origin_failed_verify" else "paid", "amount": 1 if mode == "origin_low_verify" else 50000}
        monkeypatch.setattr(server.payment_engine, "_http_request", remote)
        if mode == "invoice_disappears":
            result = invoke(server, db, tenant, "return")
            assert result.status_code == 200 and "پرداخت شما تایید شد" in result.body.decode()
            assert events == ["compute", "verify", "update_custom_gateway_invoice_status", "claim_order", "renew", "approve_renewal_order", "notify"]
            assert db.get_order(oid)["status"] == "approved" and db.get_custom_gateway_invoice(iid) is None
        else:
            with pytest.raises(HTTPException) as caught:
                invoke(server, db, tenant, "return")
            assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
            assert events == (["compute"] if mode == "origin_during_compute" else ["compute", "verify"]), "recheck after each await before subsequent provider/payment/log/claim/auth effects"
            assert db.get_order(oid)["status"] == "pending" and db.get_custom_gateway_invoice(iid)["status"] == "pending"
            assert CANARY not in str(caught.value) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("mode", ["legacy", "premigration", "origin_order", "origin_product"])
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
def test_generic_terminal_admission_without_new_parent_getters(tmp_path, tmp_path_factory, monkeypatch, target, mode, representation):
    server, db, oid, gid, iid, events, tenant = setup_case(
        tmp_path, tmp_path_factory, monkeypatch, target, mode, representation, "completed")
    try:
        db.approve_renewal_order(oid)
        events.clear()
        # Legacy completed orders never called these public getters. Admission
        # still reads persisted markers, without inventing a parent read/fault.
        for name in ["get_product", "get_config_by_id", "get_custom_config_by_id", "get_custom_config_owned", "get_custom_config_product"]:
            def fail(*args, _name=name, **kwargs):
                events.append(_name)
                raise RuntimeError("synthetic terminal parent fault")
            monkeypatch.setattr(db, name, fail)
        before = dump(db)
        if mode in ["origin_order", "origin_product"]:
            with pytest.raises(HTTPException) as caught:
                invoke(server, db, tenant, "generic")
            assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
        else:
            assert invoke(server, db, tenant, "generic") is None
        assert events == [], "terminal admission must preserve legacy parent-getter ordering without swallowing a newly introduced fault"
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("mode", ["compute_fallback", "admin_send", "admin_error"])
def test_return_recheck_fallback_and_each_admin_await(tmp_path, tmp_path_factory, monkeypatch, mode):
    server, db, oid, gid, iid, events, tenant = setup_case(
        tmp_path, tmp_path_factory, monkeypatch, "bank_reverse", "legacy", "dict", "pending")
    try:
        def mark():
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET service_kind='composite' WHERE id!=?", (oid,))
        if mode == "compute_fallback":
            async def amount(*args):
                events.append("compute")
                mark()
                raise server.custom_gateway_payment.CustomGatewayPaymentError("synthetic unavailable rate")
            monkeypatch.setattr(server.custom_gateway_payment, "compute_send_amount", amount)
        else:
            async def remote(*args, **kwargs):
                events.append("verify")
                return {"state": "paid", "amount": 1}
            monkeypatch.setattr(server.payment_engine, "_http_request", remote)
            monkeypatch.setattr(db, "list_admins", lambda: [9001, 9002])
            class Session:
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *args):
                    pass
                async def post(self, url, json):
                    events.append(("admin", json["chat_id"]))
                    mark()
                    if mode == "admin_error":
                        raise RuntimeError("synthetic notification failure")
            monkeypatch.setattr(server.aiohttp, "ClientSession", Session)
        with pytest.raises(HTTPException) as caught:
            invoke(server, db, tenant, "return")
        assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
        assert events == (["compute"] if mode == "compute_fallback" else ["compute", "verify", ("admin", 9001)]), "recheck after fallback and each admin await before the next effect"
        assert db.get_custom_gateway_invoice(iid)["status"] == "pending" and db.get_order(oid)["status"] == "pending"
    finally:
        db.close()


@pytest.mark.parametrize("marked", ["selected", "decoy"])
def test_return_fresh_invoice_keeps_configured_gateway_scope(tmp_path, tmp_path_factory, monkeypatch, marked):
    server, db, oid, gid, iid, events, tenant = setup_case(
        tmp_path, tmp_path_factory, monkeypatch, "bank_reverse", "legacy", "dict", "pending", collision=True)
    try:
        assert gid == 2 and iid == 2
        with db._get_conn() as conn:
            conn.execute("ALTER TABLE custom_gateway_invoices ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
        async def remote(*args, **kwargs):
            events.append("verify")
            with db._get_conn() as conn:
                conn.execute("UPDATE custom_gateway_invoices SET service_kind='composite' WHERE id=?", (iid if marked == "selected" else 1,))
            return {"state": "paid", "amount": 50000}
        monkeypatch.setattr(server.payment_engine, "_http_request", remote)
        if marked == "selected":
            with pytest.raises(HTTPException) as caught:
                invoke(server, db, tenant, "return")
            assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
            assert events == ["compute", "verify"]
            assert db.get_custom_gateway_invoice(iid)["status"] == "pending" and db.get_order(oid)["status"] == "pending"
        else:
            result = invoke(server, db, tenant, "return")
            assert result.status_code == 200 and "پرداخت شما تایید شد" in result.body.decode()
            assert events == ["compute", "verify", "update_custom_gateway_invoice_status", "claim_order", "renew", "approve_renewal_order", "notify"]
            assert db.get_custom_gateway_invoice(iid)["status"] == "completed" and db.get_order(oid)["status"] == "approved"
        assert db.get_custom_gateway_invoice(1)["status"] == "new"
    finally:
        db.close()
