"""Caller-level Finding 1/2 regressions, with real SQL and synthetic I/O sinks.

The renewal sink deliberately accepts everything: a downstream guard cannot
conceal an admin caller that claims/refunds before checking an owned origin.
"""
import asyncio

import httpx
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()

import handlers_admin
from tests._harness.legacy_bot import (
    FakeCallbackQuery, FakeMessage, FakeUser, RecordingBot, TelegramLog, find_handler,
)
from tests._harness.legacy_web import drain_tasks, load_admin_panel, session_cookie
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_t052_p05_extra_gateway_payment import (
    BUYER, OWNER, _open_db, _seed_scenario, p05_templates,
)
from tests.characterization.test_order_approval import shop, site, remote, stock_order, WEB_OWNER

MODES = (
    "bank_reverse_order_composite", "bank_reverse_product_composite",
    "bank_forward_order_composite", "bank_unassigned_reverse_order_composite",
    "bank_unassigned_forward_product_composite", "custom_origin_order_composite",
    "bank_reverse_other_owner_allowed", "custom_transferred_other_owner_allowed",
    "legacy_origin_allowed", "premigration_schema_allowed",
    "bank_foreign_product_composite",
)


def seed(db, mode):
    original_mode = {
        "bank_forward_order_composite": "bank_reverse_order_composite",
        "bank_unassigned_reverse_order_composite": "bank_reverse_order_composite",
        "bank_unassigned_forward_product_composite": "bank_reverse_product_composite",
        "legacy_origin_allowed": "bank_reverse_other_owner_allowed",
        "bank_foreign_product_composite": "bank_reverse_order_composite",
    }.get(mode, mode)
    _, oid, blocked = _seed_scenario(db, original_mode)
    if mode == "premigration_schema_allowed":
        db.add_configs(db.get_order(oid)["product_id"], ["vless://p07-ordinary-stock"])
    with db._get_conn() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if mode.startswith("bank_") or mode == "legacy_origin_allowed":
            cid = order["renewal_target_id"]
            origin = conn.execute("SELECT id FROM orders WHERE config_id=?", (cid,)).fetchone()[0]
            if "forward" in mode:
                conn.execute("UPDATE configs SET order_id=? WHERE id=?", (origin, cid))
                conn.execute("UPDATE orders SET config_id=NULL WHERE id=?", (origin,))
            if "unassigned" in mode:
                conn.execute("UPDATE configs SET assigned_user_id=NULL WHERE id=?", (cid,))
            if mode == "legacy_origin_allowed":
                conn.execute("UPDATE orders SET service_kind='legacy',user_id=? WHERE id=?", (BUYER, origin))
            if mode == "bank_foreign_product_composite":
                conn.execute("UPDATE configs SET assigned_user_id=7202,product_id=(SELECT id FROM products WHERE service_kind='composite') WHERE id=?", (cid,))
        conn.execute("UPDATE orders SET wallet_used=300,receipt_file_id='p07-secret-receipt' WHERE id=?", (oid,))
    db.add_wallet_credit(BUYER, 700)
    return oid, blocked


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("channel", ["telegram", "web"])
def test_admin_origin_before_claim_or_refund(
    p05_templates, tmp_path, monkeypatch, caplog, mode, representation, action, channel,
):
    db = _open_db(p05_templates, tmp_path, migrated=mode != "premigration_schema_allowed")
    try:
        oid, blocked = seed(db, mode)
        for name in ("get_order", "get_product", "get_config_by_id", "get_custom_config_by_id",
                     "get_custom_config_owned", "get_custom_config_product"):
            real = getattr(db, name)
            def read(*args, _real=real, **kwargs):
                row = _real(*args, **kwargs)
                return as_row(dict(row), representation) if row is not None else None
            monkeypatch.setattr(db, name, read)
        effects = []
        for name in ("claim_order", "reject_order", "add_wallet_credit", "approve_renewal_order",
                     "approve_order", "take_unused_configs", "log_admin_action"):
            real = getattr(db, name)
            def observe(*args, _real=real, _name=name, **kwargs):
                effects.append((_name, args))
                return _real(*args, **kwargs)
            monkeypatch.setattr(db, name, observe)
        async def renewal(database, order):
            effects.append(("renewal", (database.get_order(order["id"])["user_id"], order["id"])))
            return "synthetic renewal complete"
        monkeypatch.setattr(handlers_admin, "execute_renewal", renewal)
        log = TelegramLog()
        web = load_admin_panel(tmp_path)
        monkeypatch.setattr(web.MAIN_TENANT, "db", db)
        monkeypatch.setattr(web, "execute_renewal", renewal)
        admin = db.create_web_admin("p07_owner", "synthetic-hash", role="owner")
        async def notify(*args, **kwargs):
            effects.append(("web_publish", args))
        monkeypatch.setattr(web, "notify_user", notify)
        monkeypatch.setattr(web, "deliver_config_to_user_web", notify)
        monkeypatch.setattr(web, "tg_send", notify)
        router = handlers_admin.create_admin_router(db, is_main_bot=True)
        handler = find_handler(router, "callback_query", "cb_order_" + action)
        async def invoke():
            if channel == "telegram":
                call = FakeCallbackQuery(log, FakeUser(OWNER), f"order_{action}:{oid}",
                                         FakeMessage(log, OWNER, caption="synthetic review"))
                await handler(call, RecordingBot(log))
                return None
            cookie = session_cookie(web.ADMIN_PANEL_SECRET, admin, "p07_owner", "owner")
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
                                         base_url="http://panel.test") as client:
                response = await client.post(f"/api/orders/{oid}/{action}",
                                             headers={"Cookie": "panel_session=" + cookie})
            await drain_tasks()
            return response
        before = dump(db)
        response = asyncio.run(invoke())
        if blocked:
            assert effects == [], "composite origin reached caller claim/refund/fulfillment/publication"
            assert dump(db) == before, "composite admin review changed SQL before admission"
            assert db.get_wallet_credit(BUYER) == 700
            if channel == "web":
                assert response.status_code == 403 and "composite" in response.json()["detail"].lower()
                assert not log.events
            else:
                assert len(log.events) == 1 and log.events[0].kind == "callback_answer"
                assert log.events[0].show_alert and "composite" in (log.events[0].text or "").lower()
            assert "p07-secret-receipt" not in caplog.text
            assert all("p07-secret-receipt" not in (e.text or "") for e in log.events)
            effects.clear()
            asyncio.run(invoke())
            assert not effects and dump(db) == before, "repeat refusal mutated state"
        else:
            order = db.get_order(oid)
            assert order["status"] == ("approved" if action == "approve" else "rejected")
            assert db.get_wallet_credit(BUYER) == (700 if action == "approve" else 1000)
            names = [e[0] for e in effects]
            assert names[0] == ("claim_order" if action == "approve" else "reject_order")
            if action == "approve" and order["is_renewal"]:
                assert ("renewal", (BUYER, oid)) in effects
            assert "log_admin_action" in names
            if channel == "web":
                assert response.status_code == 200 and response.json() == {"ok": True}
            after = dump(db)
            effects.clear()
            asyncio.run(invoke())
            assert not effects and dump(db) == after, "legacy repeat duplicated claim/refund"
    finally:
        db.close()


@pytest.mark.parametrize("channel", ["telegram", "web"])
def test_pending_classification_failure_never_claims(shop, site, remote, monkeypatch, channel):
    oid = stock_order(shop)
    claims = []
    def unreadable(ident):
        raise RuntimeError("synthetic classification unavailable")
    def claim(ident):
        claims.append(ident)
        return False
    monkeypatch.setattr(shop.db, "get_product", unreadable)
    monkeypatch.setattr(shop.db, "claim_order", claim)
    before = dump(shop.db)
    async def invoke():
        if channel == "telegram":
            fn = find_handler(handlers_admin.create_admin_router(shop.db, True), "callback_query", "cb_order_approve")
            log = TelegramLog()
            await fn(FakeCallbackQuery(log, FakeUser(OWNER), f"order_approve:{oid}", FakeMessage(log, OWNER)), RecordingBot(log))
        else:
            web = load_admin_panel()
            cookie = session_cookie(web.ADMIN_PANEL_SECRET, *WEB_OWNER)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
                                         base_url="http://panel.test") as client:
                response = await client.post(f"/api/orders/{oid}/approve", headers={"Cookie": "panel_session=" + cookie})
            assert response.status_code == 500
    if channel == "telegram":
        with pytest.raises(RuntimeError, match="synthetic classification unavailable"):
            asyncio.run(invoke())
    else:
        asyncio.run(invoke())
    assert not claims and dump(shop.db) == before, "pending lookup fault reached legacy claim"
