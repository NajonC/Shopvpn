"""Signed receipt admission: origin-only markers precede auth and multipart IO."""
import json
import re

import pytest
from starlette.datastructures import UploadFile

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, OWNER, _call, _load_miniapp
from tests.integration.test_composite_typed_order_receipt_delivery import (
    USER, OTHER_USER, _open_main_db, _seed_panel_and_cat, _assign_bank_config,
)
from tests.integration.test_composite_miniapp_retrieval_guards import dump

TARGETS = ["custom", "test", "bank_forward", "bank_reverse"]
MODES = ["origin_order", "origin_product", "legacy", "foreign_origin", "bad_signature", "foreign_request", "premigration"]
CANARY = "SECRET-T053-RECEIPT-ORIGIN"


def seed_origin(tmp_path, target, mode):
    db = _open_main_db(tmp_path, migrated=mode != "premigration", add_ccp_service_kind=mode != "premigration")
    db.add_or_update_user(USER, f"u{USER}", "U")
    db.add_or_update_user(OTHER_USER, f"u{OTHER_USER}", "U")
    sid, cat = _seed_panel_and_cat(db)
    pid = db.add_product(cat, "Legacy bank", 100000)
    cpid = db.create_custom_config_product("Legacy custom", sid, flat_price_per_gb=10000)
    origin_owner = OTHER_USER if mode == "foreign_origin" else USER
    if target in ("custom", "test"):
        origin = db.create_custom_config_order(origin_owner, 10, "origin", sid, 100000, custom_product_id=cpid)
        service = db.add_custom_config(USER, sid, "legacy_service", 10, 30,
            f"https://sub.example.invalid/{CANARY}", source="test" if target == "test" else "custom_config",
            product_id=None, order_id=origin)
        kind = "custom"
    else:
        origin = db.create_order(origin_owner, pid, 100000)
        service = _assign_bank_config(db, USER, pid, f"https://sub.example.invalid/{CANARY}")
        kind = "config"
        with db._get_conn() as conn:
            if target == "bank_forward":
                conn.execute("UPDATE configs SET order_id=? WHERE id=?", (origin, service))
            else:
                conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (service,))
                conn.execute("UPDATE orders SET config_id=? WHERE id=?", (service, origin))
    origin_pid = db.add_product(cat, CANARY, 100000) if mode == "origin_product" and kind == "config" else cpid
    with db._get_conn() as conn:
        if mode in ("origin_order", "bad_signature", "foreign_request", "foreign_origin"):
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (origin,))
        elif mode == "origin_product":
            # Bank's own product stays legacy; only its originating order's product is marked.
            if kind == "config":
                conn.execute("UPDATE orders SET product_id=? WHERE id=?", (origin_pid, origin))
            table = "products" if kind == "config" else "custom_config_products"
            conn.execute(f"UPDATE {table} SET service_kind='composite' WHERE id=?", (origin_pid,))
    oid = db.create_renewal_order(USER, kind, service, "time", 0, 30, 50000)
    assert db.get_order(oid)["product_id"] == 0
    if mode != "premigration":
        assert db.get_order(oid)["service_kind"] == "legacy"
    if target == "bank_reverse":
        assert db.get_config_by_id(service)["order_id"] is None
    return db, oid


def bind_receipt_spies(server, db, monkeypatch):
    monkeypatch.setattr(server, "main_db", db)
    events = []
    auth = database.Database.add_or_update_user
    def upsert(self, *a, **kw):
        events.append(("auth", a, kw))
        return auth(self, *a, **kw)
    monkeypatch.setattr(database.Database, "add_or_update_user", upsert)
    for method in ("write", "read"):
        original = getattr(UploadFile, method)
        async def observe(self, *a, _method=method, _original=original, **kw):
            events.append((_method,))
            return await _original(self, *a, **kw)
        monkeypatch.setattr(UploadFile, method, observe)
    async def send(db_arg, token, caption, markup, photo, filename, content_type):
        assert db_arg is db and token == MAIN_TOKEN
        assert (photo, filename, content_type) == (b"synthetic-receipt", "receipt.jpg", "image/jpeg")
        assert json.loads(markup)["inline_keyboard"][0][0]["callback_data"].startswith("order_approve:")
        events.append(("send", dump(db)))
        return "synthetic-receipt-file", 1, [(OWNER, 77)]
    monkeypatch.setattr(server, "send_photo_to_admins", send)
    return events


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("mode", MODES)
def test_signed_receipt_origin_admission(tmp_path, tmp_path_factory, monkeypatch, caplog, target, mode):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, mode)
    try:
        events = bind_receipt_spies(server, db, monkeypatch)
        before = dump(db)
        actor = OTHER_USER if mode == "foreign_request" else USER
        for _ in range(2 if mode in ("origin_order", "origin_product") else 1):
            code, result = _call(server, "POST", f"/api/orders/{oid}/receipt", token=MAIN_TOKEN, tg_id=actor,
                **({"init_data": "user=%7B%22id%22%3A5101%7D&hash=deadbeef"} if mode == "bad_signature" else {}),
                files={"photo": ("receipt.jpg", b"synthetic-receipt", "image/jpeg")})
            if mode in ("origin_order", "origin_product", "bad_signature"):
                assert events == [], "receipt must refuse before auth, multipart upload/write, read or forwarding"
                assert dump(db) == before, "receipt refusal must preserve all SQL including sqlite_sequence"
                assert (code, result) == ((401, {"detail": "initData نامعتبر است."}) if mode == "bad_signature" else (403, {"detail": "composite_unsupported"}))
                assert CANARY not in str(result) + caplog.text
            elif mode == "foreign_request":
                assert code == 404 and "composite" not in str(result).lower()
                assert [e for e in events if e[0] != "write"] == [("auth", (actor, f"u{actor}", "U"), {})]
                assert dict(db.get_order(oid))["receipt_file_id"] is None
            else:
                assert (code, result) == (200, {"status": "sent"})
                assert sorted(e[0] for e in events[:2]) == ["auth", "write"]
                assert [e[0] for e in events[2:]] == ["read", "send"]
                expected = [re.sub(r"(INSERT INTO \"sqlite_sequence\" VALUES\('users',)([0-9]+)(\);)",
                    lambda m: m[1] + str(int(m[2]) + 1) + m[3], line) for line in before]
                assert events[-1][1] == expected, "only one auth upsert precedes actual forwarding"
                order = db.get_order(oid)
                assert tuple(order[k] for k in ("status", "receipt_file_id", "receipt_type", "admin_chat_id", "admin_message_id")) == ("pending", "synthetic-receipt-file", "photo", OWNER, 77)
    finally:
        db.close()


@pytest.mark.parametrize("case", ["missing", "empty", "string", "nonimage", "large", "delivery_failed", "origin_during_read", "protected_missing", "bad_signature_missing"])
def test_signed_receipt_validation_and_recheck(tmp_path, tmp_path_factory, monkeypatch, case):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, "bank_reverse", "origin_order" if case == "protected_missing" else "legacy")
    try:
        events = bind_receipt_spies(server, db, monkeypatch)
        closed = []
        close = UploadFile.close
        async def observe_close(self):
            closed.append(self.filename)
            return await close(self)
        monkeypatch.setattr(UploadFile, "close", observe_close)
        if case == "origin_during_read":
            read = UploadFile.read
            async def concurrent_origin(self, *a, **kw):
                data = await read(self, *a, **kw)
                with db._get_conn() as conn:
                    conn.execute("UPDATE orders SET service_kind='composite' WHERE config_id IS NOT NULL")
                return data
            monkeypatch.setattr(UploadFile, "read", concurrent_origin)
        if case == "delivery_failed":
            send = server.send_photo_to_admins
            async def failed_send(*a, **kw):
                await send(*a, **kw)
                return None, 0, []
            monkeypatch.setattr(server, "send_photo_to_admins", failed_send)
        kwargs = {}
        if case not in ("missing", "protected_missing", "bad_signature_missing"):
            kwargs = {"data": {"photo": "" if case == "empty" else "text"}} if case in ("empty", "string") else {
                "files": {"photo": ("receipt.jpg", b"x" * (10 * 1024 * 1024 + 1) if case == "large" else b"synthetic-receipt",
                    "text/plain" if case == "nonimage" else "image/jpeg")}}
        if case == "bad_signature_missing":
            kwargs["init_data"] = "user=%7B%22id%22%3A5101%7D&hash=deadbeef"
        before = dump(db)
        code, result = _call(server, "POST", f"/api/orders/{oid}/receipt", token=MAIN_TOKEN, tg_id=USER, **kwargs)
        expected = {"missing": 422, "empty": 422, "string": 422, "nonimage": 400, "large": 400,
            "delivery_failed": 502, "origin_during_read": 403, "protected_missing": 403, "bad_signature_missing": 401}
        assert code == expected[case], (code, result)
        if code == 422:
            assert result["detail"][0]["loc"] == ["body", "photo"]
            assert result["detail"][0]["type"] == ("value_error" if case == "string" else "missing")
        if case in ("protected_missing", "bad_signature_missing"):
            assert events == [] and dump(db) == before
        if case in ("nonimage", "large", "delivery_failed", "origin_during_read"):
            assert closed == ["receipt.jpg"], "all parsed files close even on rejection"
        if case != "delivery_failed":
            assert not any(e[0] == "send" for e in events)
        if case == "origin_during_read":
            assert result == {"detail": "composite_unsupported"}, "recheck real origin after controlled concurrent read"
        order = db.get_order(oid)
        assert tuple(order[k] for k in ("status", "receipt_file_id", "admin_chat_id", "admin_message_id")) == ("pending", None, None, None)
    finally:
        db.close()
