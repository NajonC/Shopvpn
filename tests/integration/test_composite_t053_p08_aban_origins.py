"""Aban callback origin admission and a controlled provider-handoff interleaving."""
import asyncio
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

INVOICE = "synthetic-t053-origin-aban"
CASES = [(target, mode, representation, initial)
         for target in TARGETS
         for mode in ["origin_order", "origin_product", "legacy", "foreign_origin", "premigration"]
         for representation in ["dict", "sqlite"] for initial in ["pending", "completed"]]
CASES += [(target, "origin_during_verify", representation, "pending")
          for target in TARGETS for representation in ["dict", "sqlite"]]
CASES += [(target, mode, representation, "pending")
          for target in TARGETS for mode in ["invoice_disappears", "invoice_marked_during_verify"]
          for representation in ["dict", "sqlite"]]


@pytest.mark.parametrize("target,mode,representation,initial", CASES,
                         ids=["-".join(case) for case in CASES])
def test_aban_origin_before_verification_and_claim(tmp_path, tmp_path_factory, monkeypatch, caplog,
                                                 target, mode, representation, initial):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, "legacy" if mode == "origin_during_verify" else mode)
    try:
        iid = db.create_abangateway_invoice(INVOICE, "order", oid, USER, 50000, 1)
        db.update_abangateway_invoice_status(INVOICE, initial)
        if mode == "invoice_marked_during_verify":
            with db._get_conn() as conn:
                conn.execute("ALTER TABLE abangateway_invoices ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
        events = []
        for name in ["log_webhook_event", "update_abangateway_invoice_status", "claim_order", "approve_renewal_order"]:
            original = getattr(db, name)
            def call(*args, _name=name, _original=original, **kwargs):
                events.append((_name, args, kwargs))
                return _original(*args, **kwargs)
            monkeypatch.setattr(db, name, call)
        for name in ["get_order", "get_abangateway_invoice_by_invoice_id"]:
            original = getattr(db, name)
            def read(*args, _original=original, **kwargs):
                row = _original(*args, **kwargs)
                return as_row(dict(row), representation) if row is not None else None
            monkeypatch.setattr(db, name, read)
        original_auth = database.Database.add_or_update_user
        def auth(self, *args, **kwargs):
            events.append(("auth", args, kwargs))
            return original_auth(self, *args, **kwargs)
        monkeypatch.setattr(database.Database, "add_or_update_user", auth)
        async def verify(db_arg, invoice):
            assert db_arg is db and (invoice["id"], invoice["ref_id"], invoice["user_id"]) == (iid, oid, USER)
            events.append(("verify",))
            if mode in ["invoice_disappears", "invoice_marked_during_verify"]:
                with db._get_conn() as conn:
                    if mode == "invoice_disappears":
                        conn.execute("DELETE FROM abangateway_invoices WHERE id=?", (iid,))
                    else:
                        conn.execute("UPDATE abangateway_invoices SET service_kind='composite' WHERE id=?", (iid,))
                return "verified_now"
            if mode == "origin_during_verify":
                # External handoff returns paid after eligibility changes. No timing luck.
                with db._get_conn() as conn:
                    if target.startswith("bank"):
                        conn.execute("UPDATE orders SET service_kind='composite' WHERE id!=?", (oid,))
                    else:
                        conn.execute("UPDATE orders SET service_kind='composite' WHERE id=(SELECT order_id FROM custom_configs WHERE id=(SELECT renewal_target_id FROM orders WHERE id=?))", (oid,))
                return "verified_now"
            if invoice["status"] == "completed":
                return "already_delivered"
            db.update_abangateway_invoice_status(INVOICE, "completed")
            return "verified_now"
        monkeypatch.setattr(server.abangateway_payment, "try_verify_and_finalize", verify)
        async def renew(db_arg, order):
            assert db_arg is db
            events.append(("renew", order["id"], order["user_id"]))
            return "synthetic renewal complete"
        monkeypatch.setattr(server, "execute_renewal", renew)
        class Session:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
            async def post(self, url, json):
                assert url == f"https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage"
                events.append(("notify", json))
        monkeypatch.setattr(server.aiohttp, "ClientSession", Session)
        async def payload():
            return {"invoice_id": INVOICE}
        request = SimpleNamespace(json=payload, query_params={})
        tenant = SimpleNamespace(db=db, bot_token=MAIN_TOKEN)
        before = dump(db)
        protected = mode in ["origin_order", "origin_product", "origin_during_verify", "invoice_marked_during_verify"]
        for attempt in range(1 if mode in ["origin_during_verify", "invoice_disappears", "invoice_marked_during_verify"] else 2):
            if protected:
                with pytest.raises(HTTPException) as caught:
                    asyncio.run(server.api_abangateway_webhook(request, tenant))
                assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
                if mode in ["origin_during_verify", "invoice_marked_during_verify"]:
                    assert events == [("verify",)], "recheck origin after provider await before log, claim, fulfillment or auth"
                    assert db.get_order(oid)["status"] == "pending"
                    assert db.get_abangateway_invoice(iid)["status"] == "pending"
                else:
                    assert events == [], "origin admission precedes verification, payment status/log, claim, renewal, notification and auth"
                    assert dump(db) == before, "origin refusal preserves every SQL row and sqlite_sequence"
                assert CANARY not in str(caught.value) + caplog.text
            else:
                result = asyncio.run(server.api_abangateway_webhook(request, tenant))
                if mode == "invoice_disappears":
                    assert result == {"status": "ok"}, "preserve verified legacy invoice snapshot after provider handoff"
                    assert [e[0] for e in events] == ["verify", "log_webhook_event", "claim_order", "renew", "approve_renewal_order", "notify"]
                    assert events[3] == ("renew", oid, USER)
                    assert db.get_order(oid)["status"] == "approved"
                    assert db.get_abangateway_invoice(iid) is None
                elif initial == "completed":
                    assert result == {"status": "already_delivered"}
                    assert [e[0] for e in events] == ["verify", "log_webhook_event"] * (attempt + 1)
                    assert db.get_order(oid)["status"] == "pending"
                else:
                    assert result == {"status": "ok" if attempt == 0 else "already_delivered"}
                    assert [e[0] for e in events] == (["verify", "update_abangateway_invoice_status", "log_webhook_event", "claim_order", "renew", "approve_renewal_order", "notify"] + (["verify", "log_webhook_event"] if attempt else []))
                    assert events[4] == ("renew", oid, USER)
                    assert events[6] == ("notify", {"chat_id": USER, "text": "synthetic renewal complete"})
                    assert db.get_order(oid)["status"] == "approved"
                if mode != "invoice_disappears":
                    assert db.get_abangateway_invoice(iid)["status"] == "completed"
                assert db.get_wallet_credit(USER) == 0
    finally:
        db.close()
