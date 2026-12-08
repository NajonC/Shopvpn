"""Plisio origin-only callback admission, real payment/claim SQL and offline transport."""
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

KEY = "synthetic-t053-origin-plisio-key"
TXN = "synthetic-t053-origin-plisio"
CASES = [(target, mode, representation, "new", "completed")
         for target in TARGETS
         for mode in ["origin_order", "origin_product", "legacy", "foreign_origin", "premigration"]
         for representation in ["dict", "sqlite"]]
CASES += [(target, mode, "dict", initial, incoming)
          for target in TARGETS for mode in ["origin_order", "origin_product"]
          for initial in ["new", "completed"] for incoming in ["pending", "expired", "completed"]
          if (initial, incoming) != ("new", "completed")]


def bind_effects(server, db, monkeypatch, events, representation):
    """Observe actual local effects; substitute only remote renewal and Telegram."""
    for name in ["log_webhook_event", "update_crypto_invoice_status", "claim_order", "approve_renewal_order"]:
        original = getattr(db, name)
        def call(*args, _name=name, _original=original, **kwargs):
            events.append((_name, args, kwargs))
            return _original(*args, **kwargs)
        monkeypatch.setattr(db, name, call)
    for name in ["get_order", "get_crypto_invoice_by_txn"]:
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


@pytest.mark.parametrize("target,mode,representation,initial,incoming", CASES,
                         ids=["-".join(case) for case in CASES])
def test_plisio_origin_before_payment_and_claim(tmp_path, tmp_path_factory, monkeypatch, caplog,
                                               target, mode, representation, initial, incoming):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, mode)
    try:
        db.set_setting("plisio_api_key", KEY)
        iid = db.create_crypto_invoice(TXN, "order", oid, USER, 50000, 1)
        with db._get_conn() as conn:
            conn.execute("UPDATE crypto_invoices SET status=? WHERE id=?", (initial, iid))
        events = []
        bind_effects(server, db, monkeypatch, events, representation)
        body = {"txn_id": TXN, "status": incoming, "currency": "USDT_TRX"}
        body["verify_hash"] = hmac.new(KEY.encode(), json.dumps(body, separators=(",", ":")).encode(), hashlib.sha1).hexdigest()
        async def payload():
            return dict(body)
        request = SimpleNamespace(json=payload, query_params={})
        tenant = SimpleNamespace(db=db, bot_token=MAIN_TOKEN)
        before = dump(db)
        protected = mode in ["origin_order", "origin_product"]
        for attempt in range(2):
            if protected:
                with pytest.raises(HTTPException) as caught:
                    asyncio.run(server.api_plisio_webhook(request, tenant))
                assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
                assert events == [], "origin admission precedes payment status/log, claim, renewal, delivery and auth"
                assert dump(db) == before, "origin refusal preserves every SQL row and sqlite_sequence"
                assert CANARY not in str(caught.value) + caplog.text
            else:
                result = asyncio.run(server.api_plisio_webhook(request, tenant))
                assert result == {"status": "ok" if attempt == 0 else "already_completed"}
                names = [event[0] for event in events]
                assert names == (["log_webhook_event", "update_crypto_invoice_status", "claim_order", "renew", "approve_renewal_order", "notify"] + (["log_webhook_event"] if attempt else []))
                assert events[3] == ("renew", oid, USER)
                assert events[5] == ("notify", {"chat_id": USER, "text": "synthetic renewal complete"})
                assert db.get_order(oid)["status"] == "approved"
                assert db.get_crypto_invoice(iid)["status"] == "completed"
                assert db.get_wallet_credit(USER) == 0
    finally:
        db.close()
