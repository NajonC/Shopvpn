"""T050-CG-P08: handlers_user.py service & AI-dispatch parent-record resolution guard tests (tasks T050 / T052 / T053).

Closes Astra findings.tsv:24-44,72-81 and Neon Gap 4b across:
- _my_orders_items (L2671), _show_my_orders_list (L2844), cb_account_orders (L2615), cb_my_orders_back (L2861)
- service read/disclosure handlers (T050jz-ka): cb_my_orders_view (L2866), cb_my_orders_refresh (L2895),
  cb_service_inquiry (L2923), cb_my_orders_links (L3002), cb_service_qr (L3096), cb_service_history (L3432)
- service destruction & toggle handlers (T050kb-ke): cb_my_orders_delete_ask (L3028),
  cb_my_orders_delete_confirm (L3049, including direct owned-row resolution for disabled/hidden bank configs),
  cb_service_cut_ask (L3118), cb_service_cut_confirm (L3142), cb_service_toggle (L3207)
- service autorenew, rename & transfer handlers (T050w-ab): cb_service_autorenew_toggle (L3316),
  cb_service_rename_ask (L3240), service_rename_receive (L3273), cb_service_transfer_ask (L3345),
  service_transfer_receive (L3367), cb_service_transfer_confirm (L3397)
- AI-dispatch handlers via ai_chat_receive (L5744, T050kl-kq): _ai_finalize_wallet_renewal (L5958),
  _ai_toggle_auto_renew (L6023), _ai_send_service_qr (L6046), _ai_send_individual_configs (L6059),
  _ai_toggle_service_enabled (L6081), _ai_rename_service (L6109), _ai_regenerate_service_access (L6156),
  _ai_transfer_service (L6177), _ai_delete_service (L6204)

All tests run on real composite.migrations.migrate v1 schemas (products, orders,
test_config_plans carry real service_kind; configs and custom_configs have NO
service_kind column), optional custom_config_products.service_kind schemas, and
unmigrated pre-migration schemas (zero service_kind columns), without monkeypatching
DB row readers.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery,
    FakeMessage,
    FakeUser,
    RecordingBot,
    TelegramLog,
    callback_rows,
    find_handler,
    make_state,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

import database
import handlers_user
from composite import migrations
from panel_providers.base import PanelUserResult
from states import CustomConfigFlow, ServiceRenameFlow, ServiceTransferFlow
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 5301
OTHER_USER = 5302
FOREIGN = 5303

CANARY = "SECRET-P8-COMP"
HIST_CANARY = "SECRET-P8-HIST"
GENERIC_AI_REPLIES = ["در حال بررسی... ⏳", "synthetic assistant reply"]


def _table_cols(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _open_db(tmp_path: Path, *, migrated: bool = True, add_ccp_kind: bool = False) -> database.Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    if migrated:
        db.close()
        pre = tmp_path / "pre_upgrade"
        pre.mkdir(exist_ok=True)
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre,
                base_dir=tmp_path,
            ),
            expected_release="001-composite-subscriptions-p8",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_cols(db, "products")
        assert "service_kind" in _table_cols(db, "orders")
        assert "service_kind" in _table_cols(db, "test_config_plans")
        assert "service_kind" not in _table_cols(db, "configs")
        assert "service_kind" not in _table_cols(db, "custom_configs")
        assert "service_kind" not in _table_cols(db, "custom_config_products")
        if add_ccp_kind:
            with db._get_conn() as conn:
                conn.execute(
                    "ALTER TABLE custom_config_products "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
    else:
        for tbl in (
            "products",
            "orders",
            "configs",
            "custom_configs",
            "custom_config_products",
            "test_config_plans",
        ):
            assert "service_kind" not in _table_cols(db, tbl)
    return db


def _mark_composite(db: database.Database, table: str, row_id: int) -> None:
    with db._get_conn() as conn:
        conn.execute(f"UPDATE {table} SET service_kind='composite' WHERE id=?", (row_id,))


def _flat_callbacks(events) -> list[str]:
    out = []
    for e in events:
        if e.reply_markup:
            for row in getattr(e.reply_markup, "inline_keyboard", []):
                for btn in row:
                    if btn.callback_data:
                        out.append(btn.callback_data)
    return out


def _install_fakes(monkeypatch, db: database.Database) -> SimpleNamespace:
    calls: list[tuple] = []
    effects: list[tuple] = []
    history_reads: list[int] = []

    revoked_urls: dict[str, str] = {}

    class FakeProvider:
        async def get_user(self, username: str):
            calls.append(("get_user", username))
            return PanelUserResult(username, revoked_urls.get(username, f"https://sub.example.invalid/live-{username}"))

        async def get_user_usage(self, username: str):
            calls.append(("usage", username))
            return {"status": "active"}

        async def delete_user(self, username: str):
            effects.append(("delete_remote", username))

        async def revoke_credentials(self, username: str):
            effects.append(("revoke_remote", username))
            revoked_urls[username] = "https://sub.example.invalid/replaced-p8"
            return PanelUserResult(username, revoked_urls[username])

        async def set_enabled(self, username: str, enabled: bool):
            effects.append(("set_enabled_remote", username, enabled))

        async def rename_user(self, old: str, new: str):
            effects.append(("rename_remote", old, new))

    def fake_provider(server):
        calls.append(("provider", server["id"]))
        return FakeProvider()

    async def fake_fetch(url: str):
        calls.append(("fetch", url))
        return {
            "ok": True,
            "upload": 1024**3,
            "download": 2 * 1024**3,
            "total": 10 * 1024**3,
            "expire": None,
        }

    async def fake_links(url: str):
        calls.append(("links", url))
        return ["vless://synthetic-p8@node.invalid:443#leg"]

    def fake_qr(url: str):
        calls.append(("qr", url))
        return b"synthetic-qr-p8"

    async def fake_execute_renewal(db_arg, order):
        effects.append(("execute_renewal", order["id"]))
        return True, "synthetic renewal completed"

    monkeypatch.setattr(handlers_user, "get_provider", fake_provider)
    monkeypatch.setattr(handlers_user, "fetch_sub_info", fake_fetch)
    monkeypatch.setattr(handlers_user, "fetch_individual_links", fake_links)
    monkeypatch.setattr(handlers_user, "build_qr_bytes", fake_qr)
    monkeypatch.setattr(handlers_user, "execute_renewal", fake_execute_renewal)

    orig_hist = db.get_custom_config_history

    def spy_hist(cc_id: int):
        history_reads.append(cc_id)
        return orig_hist(cc_id)

    monkeypatch.setattr(db, "get_custom_config_history", spy_hist)

    for method in (
        "delete_owned_config",
        "delete_owned_custom_config",
        "update_custom_config_subscription_url",
        "set_custom_config_enabled",
        "set_custom_config_auto_renew",
        "rename_custom_config",
        "transfer_custom_config",
        "add_custom_config_history",
        "add_wallet_credit",
        "create_renewal_order",
        "approve_renewal_order",
    ):
        orig = getattr(db, method)

        def _wrap(*args, _m=method, _o=orig, **kwargs):
            effects.append((_m, *args))
            return _o(*args, **kwargs)

        monkeypatch.setattr(db, method, _wrap)

    return SimpleNamespace(calls=calls, effects=effects, history_reads=history_reads)


def _seed_base(db: database.Database) -> SimpleNamespace:
    db.add_or_update_user(BUYER, "buyer5301", "Buyer")
    db.add_or_update_user(OTHER_USER, "other5302", "Other")
    db.add_or_update_user(FOREIGN, "foreign5303", "Foreign")
    db.add_wallet_credit(BUYER, 50000)
    db.add_wallet_credit(OTHER_USER, 50000)
    db.add_wallet_credit(FOREIGN, 50000)
    db.set_setting("renewal_price_per_gb", "1000")
    db.set_setting("renewal_price_per_day", "300")

    sid = db.add_panel_server(
        "Panel P8",
        "3xui",
        "https://panel.example.invalid",
        "fake-user",
        "fake-password",
    )
    cat = db.add_category("Catalog P8")
    leg_bank_pid = db.add_product(cat, "Legacy Bank Plan", 10000)
    leg_auto_pid = db.add_product(
        cat,
        "Legacy Full Renewal",
        12000,
        is_auto_provision=True,
        auto_provision_volume_gb=20,
        provision_server_id=sid,
    )
    leg_ccp_id = db.create_custom_config_product("Legacy Custom Product", sid, min_gb=5, max_gb=100)
    leg_test_plan_id = db.create_test_config_plan("Legacy Trial Plan", "ltst", sid, 512, 24)

    db.add_configs(leg_bank_pid, ["https://sub.example.invalid/leg-bank"])
    with db._get_conn() as conn:
        leg_cid = conn.execute(
            "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1",
            (leg_bank_pid,),
        ).fetchone()["id"]
    leg_bank_oid = db.create_order(BUYER, leg_bank_pid, 10000)
    assert db.approve_order(leg_bank_oid, leg_cid)
    with db._get_conn() as conn:
        conn.execute("UPDATE configs SET is_used=1, assigned_user_id=? WHERE id=?", (BUYER, leg_cid))

    leg_custom_oid = db.create_custom_config_order(
        BUYER, 15, "leg_custom_1", sid, 15000, custom_product_id=leg_ccp_id, custom_duration_days=30
    )
    assert db.approve_custom_config_order(leg_custom_oid)
    leg_cc_id = db.add_custom_config(
        BUYER,
        sid,
        "leg_custom_1",
        15,
        30,
        "https://sub.example.invalid/leg-custom",
        order_id=leg_custom_oid,
        expires_at="2099-01-01T00:00:00",
        source="custom_config",
        product_id=leg_ccp_id,
    )
    return SimpleNamespace(
        sid=sid,
        cat=cat,
        leg_bank_pid=leg_bank_pid,
        leg_auto_pid=leg_auto_pid,
        leg_ccp_id=leg_ccp_id,
        leg_test_plan_id=leg_test_plan_id,
        leg_cid=leg_cid,
        leg_bank_oid=leg_bank_oid,
        leg_custom_oid=leg_custom_oid,
        leg_cc_id=leg_cc_id,
    )


def _add_bank_service(
    db: database.Database,
    *,
    user_id: int,
    cfg_pid: int,
    order_pid: int,
    link: str,
    clear_cfg_order: bool = False,
    origin_order_id: int | None = None,
) -> tuple[int, int]:
    db.add_configs(cfg_pid, [link])
    with db._get_conn() as conn:
        cid = conn.execute(
            "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1",
            (cfg_pid,),
        ).fetchone()["id"]
    oid = db.create_order(user_id, order_pid, 10000)
    assert db.approve_order(oid, cid)
    with db._get_conn() as conn:
        conn.execute("UPDATE configs SET is_used=1, assigned_user_id=? WHERE id=?", (user_id, cid))
        if clear_cfg_order:
            conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (cid,))
        elif origin_order_id is not None:
            conn.execute("UPDATE configs SET order_id=? WHERE id=?", (origin_order_id, cid))
    return cid, oid


def _seed_composite_item(db: database.Database, base: SimpleNamespace, mode: str) -> str:
    """Seed one parent-only composite item (bank, pending order, or custom) and return its cb_id."""
    if mode == "bank_cfg_product":
        comp_pid = db.add_product(base.cat, f"{CANARY}-bank-prod", 11000)
        _mark_composite(db, "products", comp_pid)
        cid, _ = _add_bank_service(
            db, user_id=BUYER, cfg_pid=comp_pid, order_pid=base.leg_bank_pid,
            link=f"https://sub.example.invalid/{CANARY}-bank",
        )
        return f"c{cid}"
    if mode == "bank_order_product":
        comp_pid = db.add_product(base.cat, f"{CANARY}-ord-prod", 11000)
        _mark_composite(db, "products", comp_pid)
        cid, _ = _add_bank_service(
            db, user_id=BUYER, cfg_pid=base.leg_bank_pid, order_pid=comp_pid,
            link=f"https://sub.example.invalid/{CANARY}-bank", clear_cfg_order=True,
        )
        return f"c{cid}"
    if mode == "bank_cfg_origin_order":
        orig_oid = db.create_order(BUYER, base.leg_bank_pid, 10000)
        _mark_composite(db, "orders", orig_oid)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='rejected' WHERE id=?", (orig_oid,))
        cid, _ = _add_bank_service(
            db, user_id=BUYER, cfg_pid=base.leg_bank_pid, order_pid=base.leg_bank_pid,
            link=f"https://sub.example.invalid/{CANARY}-bank", origin_order_id=orig_oid,
        )
        return f"c{cid}"
    if mode == "bank_disabled_hidden_cfg_product":
        comp_pid = db.add_product(base.cat, f"{CANARY}-hid-bank", 11000)
        _mark_composite(db, "products", comp_pid)
        cid, oid = _add_bank_service(
            db, user_id=BUYER, cfg_pid=comp_pid, order_pid=base.leg_bank_pid,
            link=f"https://sub.example.invalid/{CANARY}-hid-bank",
        )
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET is_disabled=1 WHERE id=?", (cid,))
            conn.execute("UPDATE orders SET user_deleted=1 WHERE id=?", (oid,))
        return f"c{cid}"
    if mode == "pending_ordinary_product":
        comp_pid = db.add_product(base.cat, f"{CANARY}-pend-prod", 11000)
        _mark_composite(db, "products", comp_pid)
        oid = db.create_order(BUYER, comp_pid, 11000)
        return f"o{oid}"
    if mode == "pending_custom_ccp":
        comp_ccp = db.create_custom_config_product(f"{CANARY}-pend-ccp", base.sid, min_gb=5, max_gb=50)
        _mark_composite(db, "custom_config_products", comp_ccp)
        oid = db.create_custom_config_order(
            BUYER, 10, f"{CANARY}_pend_u", base.sid, 10000, custom_product_id=comp_ccp, custom_duration_days=30
        )
        return f"o{oid}"
    if mode == "origin_order_composite":
        oid = db.create_custom_config_order(
            BUYER, 10, "comp_ord_cc", base.sid, 10000, custom_product_id=base.leg_ccp_id, custom_duration_days=30
        )
        assert db.approve_custom_config_order(oid)
        _mark_composite(db, "orders", oid)
        cc_id = db.add_custom_config(
            BUYER, base.sid, "comp_ord_cc", 10, 30, f"https://sub.example.invalid/{CANARY}-custom",
            order_id=oid, expires_at="2099-01-01T00:00:00", source="custom_config", product_id=base.leg_ccp_id,
        )
    elif mode == "origin_order_product_composite":
        comp_auto = db.add_product(
            base.cat, f"{CANARY}-direct-prod", 14000,
            is_auto_provision=True, auto_provision_volume_gb=25, provision_server_id=base.sid,
        )
        _mark_composite(db, "products", comp_auto)
        oid = db.create_order(BUYER, comp_auto, 14000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,))
        cc_id = db.add_custom_config(
            BUYER, base.sid, "comp_direct_cc", 25, 30, f"https://sub.example.invalid/{CANARY}-direct",
            order_id=oid, expires_at="2099-01-01T00:00:00", source="direct_product", product_id=None,
        )
    elif mode == "ccp_parent":
        comp_ccp = db.create_custom_config_product(f"{CANARY}-ccp", base.sid, min_gb=5, max_gb=100)
        _mark_composite(db, "custom_config_products", comp_ccp)
        cc_id = db.add_custom_config(
            BUYER, base.sid, "comp_ccp_cc", 10, 30, f"https://sub.example.invalid/{CANARY}-ccp",
            order_id=None, expires_at="2099-01-01T00:00:00", source="custom_config", product_id=comp_ccp,
        )
    elif mode == "origin_order_ccp":
        comp_ccp = db.create_custom_config_product(f"{CANARY}-ord-ccp", base.sid, min_gb=5, max_gb=100)
        _mark_composite(db, "custom_config_products", comp_ccp)
        oid = db.create_custom_config_order(
            BUYER, 10, "comp_ord_ccp_cc", base.sid, 10000, custom_product_id=comp_ccp, custom_duration_days=30
        )
        assert db.approve_custom_config_order(oid)
        cc_id = db.add_custom_config(
            BUYER, base.sid, "comp_ord_ccp_cc", 10, 30, f"https://sub.example.invalid/{CANARY}-ord-ccp",
            order_id=oid, expires_at="2099-01-01T00:00:00", source="custom_config", product_id=None,
        )
    elif mode in ("test_plan_active", "test_plan_inactive"):
        comp_tp = db.create_test_config_plan(f"{CANARY}-trial", "ctst", base.sid, 512, 24)
        _mark_composite(db, "test_config_plans", comp_tp)
        if mode == "test_plan_inactive":
            db.update_test_config_plan(comp_tp, is_active=0)
        cc_id = db.add_custom_config(
            BUYER, base.sid, f"comp_{mode}", 1, 1, f"https://sub.example.invalid/{CANARY}-trial",
            order_id=None, expires_at="2099-01-01T00:00:00", source="test", product_id=comp_tp,
        )
    else:
        raise ValueError(f"Unknown mode: {mode}")

    db.add_custom_config_history(cc_id, "audit_note", HIST_CANARY)
    return f"x{cc_id}"


def _need_ccp(mode: str) -> bool:
    return mode in ("pending_custom_ccp", "ccp_parent", "origin_order_ccp")


def _invoke_cb(router, handler_name: str, data: str, *, user_id: int = BUYER, with_bot: bool = False, with_state: bool = False, init_state=None, init_data=None):
    async def _run():
        log = TelegramLog()
        user = FakeUser(user_id)
        msg = FakeMessage(log, user_id, from_user=user)
        bot = RecordingBot(log)
        call = FakeCallbackQuery(log, user, data, msg)
        call.bot = bot
        fn = find_handler(router, "callback_query", handler_name)
        if with_state:
            st = make_state(user_id)
            if init_state is not None:
                await st.set_state(init_state)
            if init_data is not None:
                await st.set_data(dict(init_data))
            await fn(call, st)
            return log.events, await st.get_state(), await st.get_data()
        if with_bot:
            await fn(call, bot)
        else:
            await fn(call)
        return log.events

    return asyncio.run(_run())


def _invoke_msg(router, handler_name: str, text: str, *, user_id: int = BUYER, init_state=None, init_data=None):
    async def _run():
        log = TelegramLog()
        user = FakeUser(user_id)
        msg = FakeMessage(log, user_id, from_user=user, text=text)
        st = make_state(user_id)
        if init_state is not None:
            await st.set_state(init_state)
        if init_data is not None:
            await st.set_data(dict(init_data))
        fn = find_handler(router, "message", handler_name)
        await fn(msg, st)
        return log.events, await st.get_state(), await st.get_data()

    return asyncio.run(_run())


def _invoke_ai(router, monkeypatch, ui_action: dict, *, user_id: int = BUYER):
    import inspect

    async def fake_reply(*args, **kwargs):
        return {"reply": "synthetic assistant reply", "escalate": False, "ui_action": ui_action}

    monkeypatch.setattr(handlers_user.ai_support, "get_reply", fake_reply)

    async def _run():
        log = TelegramLog()
        user = FakeUser(user_id)
        msg = FakeMessage(log, user_id, from_user=user, text="synthetic request")
        bot = RecordingBot(log)
        st = make_state(user_id)
        fn = find_handler(router, "message", "ai_chat_receive")
        inspect.getclosurevars(fn).nonlocals["_ai_last_call_at"].clear()
        await fn(msg, st, bot)
        return log.events, await st.get_state(), await st.get_data()

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Group 1: List filtering (_my_orders_items, _show_my_orders_list, cb_account_orders, cb_my_orders_back)
# ---------------------------------------------------------------------------

LIST_COMP_CASES = [
    ("account", m)
    for m in (
        "bank_cfg_product",
        "bank_order_product",
        "bank_cfg_origin_order",
        "pending_ordinary_product",
        "pending_custom_ccp",
        "origin_order_composite",
        "origin_order_product_composite",
        "ccp_parent",
        "origin_order_ccp",
        "test_plan_active",
        "test_plan_inactive",
    )
] + [
    ("back", "bank_cfg_product"),
    ("back", "pending_ordinary_product"),
    ("back", "origin_order_composite"),
]


@pytest.mark.parametrize("entry,mode", LIST_COMP_CASES)
def test_service_list_filters_parent_composite_items(tmp_path, monkeypatch, caplog, entry, mode):
    db = _open_db(tmp_path / f"list_{entry}_{mode}", migrated=True, add_ccp_kind=_need_ccp(mode))
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        fn_name = "cb_account_orders" if entry == "account" else "cb_my_orders_back"
        cb_data = "acct:orders" if entry == "account" else "mo_back"
        with caplog.at_level("WARNING"):
            events = _invoke_cb(router, fn_name, cb_data)
        cbs = _flat_callbacks(events)
        assert f"mo_v:{comp_cb}" not in cbs, (entry, mode, cbs)
        assert f"mo_v:c{base.leg_cid}" in cbs
        assert f"mo_v:x{base.leg_cc_id}" in cbs
        assert CANARY not in str(events) + caplog.text
        assert fakes.calls == [] and fakes.effects == []
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 2: Service read/disclosure handlers (T050jz-ka contract: ValueError('composite_unsupported'))
# ---------------------------------------------------------------------------

READ_HANDLERS = {
    "view": ("cb_my_orders_view", "mo_v", False),
    "refresh": ("cb_my_orders_refresh", "mo_refresh", False),
    "inquiry": ("cb_service_inquiry", "svc_inquiry", False),
    "links": ("cb_my_orders_links", "mo_links", False),
    "qr": ("cb_service_qr", "svc_qr", True),
    "history": ("cb_service_history", "svc_hist", False),
}

BANK_PENDING_READ_CASES = [
    (act, m)
    for act in ("view", "refresh")
    for m in ("bank_cfg_product", "bank_order_product", "bank_cfg_origin_order", "pending_ordinary_product", "pending_custom_ccp")
] + [
    (act, m)
    for act in ("links", "qr")
    for m in ("bank_cfg_product", "bank_order_product")
]


@pytest.mark.parametrize("action,mode", BANK_PENDING_READ_CASES)
def test_service_reads_bank_and_pending_parent_composite_refused(tmp_path, monkeypatch, caplog, action, mode):
    db = _open_db(tmp_path / f"read_bp_{action}_{mode}", migrated=True, add_ccp_kind=_need_ccp(mode))
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        fn_name, prefix, with_bot = READ_HANDLERS[action]
        before = dump(db)
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_cb(router, fn_name, f"{prefix}:{comp_cb}", with_bot=with_bot)
        assert fakes.calls == [] and fakes.effects == []
        assert CANARY not in caplog.text
        assert dump(db) == before
    finally:
        db.close()


CUSTOM_READ_CASES = [
    (act, m)
    for act in ("view", "refresh", "inquiry", "links", "qr", "history")
    for m in ("origin_order_composite", "ccp_parent", "test_plan_inactive")
] + [
    (act, m)
    for act in ("inquiry", "history")
    for m in ("origin_order_product_composite", "origin_order_ccp", "test_plan_active")
]


@pytest.mark.parametrize("action,mode", CUSTOM_READ_CASES)
def test_service_reads_custom_parent_composite_refused(tmp_path, monkeypatch, caplog, action, mode):
    db = _open_db(tmp_path / f"read_c_{action}_{mode}", migrated=True, add_ccp_kind=_need_ccp(mode))
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        fn_name, prefix, with_bot = READ_HANDLERS[action]
        before = dump(db)
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_cb(router, fn_name, f"{prefix}:{comp_cb}", with_bot=with_bot)
        assert fakes.calls == [] and fakes.effects == [] and fakes.history_reads == []
        assert CANARY not in caplog.text and HIST_CANARY not in caplog.text
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 3: Service destruction & toggle handlers (T050kb-ke contract: ValueError('composite_unsupported'))
# ---------------------------------------------------------------------------

DESTRUCT_HANDLERS = {
    "delete_ask": ("cb_my_orders_delete_ask", "mo_del"),
    "delete_confirm": ("cb_my_orders_delete_confirm", "mo_delok"),
    "cut_ask": ("cb_service_cut_ask", "svc_cut"),
    "cut_confirm": ("cb_service_cut_confirm", "svc_cutok"),
    "toggle": ("cb_service_toggle", "svc_toggle"),
}

BANK_DESTRUCT_CASES = [
    ("delete_ask", "bank_cfg_product"),
    ("delete_ask", "bank_order_product"),
    ("delete_ask", "bank_cfg_origin_order"),
    ("delete_confirm", "bank_cfg_product"),
    ("delete_confirm", "bank_order_product"),
    ("delete_confirm", "bank_cfg_origin_order"),
    ("delete_confirm", "bank_disabled_hidden_cfg_product"),
]


@pytest.mark.parametrize("action,mode", BANK_DESTRUCT_CASES)
def test_service_destruction_bank_parent_composite_refused(tmp_path, monkeypatch, caplog, action, mode):
    db = _open_db(tmp_path / f"dest_b_{action}_{mode}", migrated=True)
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        fn_name, prefix = DESTRUCT_HANDLERS[action]
        before = dump(db)
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_cb(router, fn_name, f"{prefix}:{comp_cb}")
        assert fakes.calls == [] and fakes.effects == []
        assert CANARY not in caplog.text
        assert dump(db) == before
    finally:
        db.close()


CUSTOM_DESTRUCT_CASES = [
    (act, m)
    for act in ("delete_ask", "delete_confirm", "cut_ask", "cut_confirm", "toggle")
    for m in ("origin_order_composite", "ccp_parent", "test_plan_inactive")
] + [
    (act, m)
    for act in ("delete_confirm", "toggle")
    for m in ("origin_order_product_composite", "origin_order_ccp", "test_plan_active")
]


@pytest.mark.parametrize("action,mode", CUSTOM_DESTRUCT_CASES)
def test_service_destruction_and_toggle_custom_parent_composite_refused(tmp_path, monkeypatch, caplog, action, mode):
    db = _open_db(tmp_path / f"dest_c_{action}_{mode}", migrated=True, add_ccp_kind=_need_ccp(mode))
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        fn_name, prefix = DESTRUCT_HANDLERS[action]
        before = dump(db)
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_cb(router, fn_name, f"{prefix}:{comp_cb}")
        assert fakes.calls == [] and fakes.effects == []
        assert CANARY not in caplog.text
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 4: Service autorenew, rename & transfer handlers (T050w-ab alert/message refusal contract)
# ---------------------------------------------------------------------------

W_TO_AB_CASES = [
    (act, m)
    for act in ("autorenew", "rename_ask", "rename_receive", "transfer_ask", "transfer_receive", "transfer_confirm")
    for m in ("origin_order_composite", "ccp_parent", "test_plan_inactive")
] + [
    (act, m)
    for act in ("autorenew", "transfer_confirm")
    for m in ("origin_order_product_composite", "origin_order_ccp", "test_plan_active")
]


@pytest.mark.parametrize("action,mode", W_TO_AB_CASES)
def test_service_w_to_ab_parent_composite_refused(tmp_path, monkeypatch, caplog, action, mode):
    db = _open_db(tmp_path / f"wab_{action}_{mode}", migrated=True, add_ccp_kind=_need_ccp(mode))
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        with caplog.at_level("WARNING"):
            if action == "autorenew":
                events = _invoke_cb(router, "cb_service_autorenew_toggle", f"svc_autorenew:{comp_cb}")
                assert len(events) == 1 and events[0].kind == "callback_answer", (action, mode, events)
                assert "composite" in (events[0].text or "").lower(), (action, mode, events)
            elif action == "rename_ask":
                events, st, data = _invoke_cb(
                    router, "cb_service_rename_ask", f"svc_rename:{comp_cb}",
                    with_state=True, init_state=CustomConfigFlow.waiting_product_select, init_data={"sentinel": "keep"},
                )
                assert len(events) == 1 and events[0].kind == "callback_answer", (action, mode, events)
                assert "composite" in (events[0].text or "").lower(), (action, mode, events)
                assert st == CustomConfigFlow.waiting_product_select.state and data == {"sentinel": "keep"}
            elif action == "rename_receive":
                events, st, data = _invoke_msg(
                    router, "service_rename_receive", "renamed_ok",
                    init_state=ServiceRenameFlow.waiting_suffix, init_data={"sentinel": "keep", "cb_id": comp_cb},
                )
                assert len(events) == 1 and events[0].kind == "message_answer", (action, mode, events)
                assert "composite" in (events[0].text or "").lower(), (action, mode, events)
                assert st == ServiceRenameFlow.waiting_suffix.state and data == {"sentinel": "keep", "cb_id": comp_cb}
            elif action == "transfer_ask":
                events, st, data = _invoke_cb(
                    router, "cb_service_transfer_ask", f"svc_transfer:{comp_cb}",
                    with_state=True, init_state="sentinel-state", init_data={"sentinel": "keep"},
                )
                assert len(events) == 1 and events[0].kind == "callback_answer", (action, mode, events)
                assert "composite" in (events[0].text or "").lower(), (action, mode, events)
                assert st == "sentinel-state" and data == {"sentinel": "keep"}
            elif action == "transfer_receive":
                events, st, data = _invoke_msg(
                    router, "service_transfer_receive", str(OTHER_USER),
                    init_state=ServiceTransferFlow.waiting_target_id, init_data={"sentinel": "keep", "cb_id": comp_cb},
                )
                assert len(events) == 1 and events[0].kind == "message_answer", (action, mode, events)
                assert "composite" in (events[0].text or "").lower(), (action, mode, events)
                assert st == ServiceTransferFlow.waiting_target_id.state and data == {"sentinel": "keep", "cb_id": comp_cb}
            elif action == "transfer_confirm":
                events = _invoke_cb(router, "cb_service_transfer_confirm", f"svc_transok:{comp_cb}:{OTHER_USER}")
                assert len(events) == 1 and events[0].kind == "callback_answer", (action, mode, events)
                assert "composite" in (events[0].text or "").lower(), (action, mode, events)
            else:
                raise ValueError(action)
        assert fakes.calls == [] and fakes.effects == []
        assert CANARY not in str(events) + caplog.text
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 5: AI-dispatch handlers via ai_chat_receive (T050kl-kq contract: ValueError('composite_unsupported'))
# ---------------------------------------------------------------------------

def _ai_action(action_type: str, service_id: str, renewal_pid: int, *, renew_mode: str | None = None) -> dict:
    if action_type == "finalize_wallet_renewal":
        m = renew_mode or ("time" if service_id.startswith("c") else "full")
        return {
            "type": "finalize_wallet_renewal",
            "service_id": service_id,
            "mode": m,
            "amount": 5 if m == "volume" else 10,
            "product_id": renewal_pid if m == "full" else None,
        }
    if action_type in ("toggle_auto_renew", "toggle_service_enabled"):
        return {"type": action_type, "service_id": service_id, "enabled": True}
    if action_type == "rename_service":
        return {"type": "rename_service", "service_id": service_id, "new_name": "renamed_ok"}
    if action_type in ("send_service_qr", "send_individual_configs", "regenerate_service_access", "delete_service"):
        return {"type": action_type, "service_id": service_id}
    if action_type == "transfer_service":
        return {"type": "transfer_service", "service_id": service_id, "target_telegram_id": OTHER_USER}
    raise ValueError(action_type)


AI_BANK_CASES = [
    (act, m)
    for act in ("finalize_wallet_renewal", "send_service_qr", "send_individual_configs", "delete_service")
    for m in ("bank_cfg_product", "bank_order_product", "bank_cfg_origin_order")
]


@pytest.mark.parametrize("action_type,mode", AI_BANK_CASES)
def test_ai_dispatch_bank_parent_composite_refused(tmp_path, monkeypatch, caplog, action_type, mode):
    db = _open_db(tmp_path / f"ai_b_{action_type}_{mode}", migrated=True)
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(db, base, mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        action = _ai_action(action_type, comp_cb, base.leg_auto_pid)
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_ai(router, monkeypatch, action)
        assert fakes.calls == [] and fakes.effects == []
        # Generic conversation logging is retained while all non-AI tables stay unchanged.
        after = dump(db)
        assert [v for v in after if "ai_" not in v] == [v for v in before if "ai_" not in v]
        assert len(db.get_ai_conversation(BUYER)) == 2
        assert CANARY not in caplog.text
    finally:
        db.close()


ALL_AI_SERVICE_ACTIONS = [
    "finalize_wallet_renewal",
    "toggle_auto_renew",
    "toggle_service_enabled",
    "rename_service",
    "send_service_qr",
    "send_individual_configs",
    "regenerate_service_access",
    "transfer_service",
    "delete_service",
]

AI_CUSTOM_CASES = [
    (act, m, None)
    for act in ALL_AI_SERVICE_ACTIONS
    for m in ("origin_order_composite", "ccp_parent", "test_plan_inactive")
] + [
    ("finalize_wallet_renewal", "origin_order_product_composite", "volume"),
    ("finalize_wallet_renewal", "origin_order_ccp", "time"),
    ("delete_service", "test_plan_active", None),
    ("finalize_wallet_renewal", "legacy_target_comp_sku", "full"),
]


@pytest.mark.parametrize("action_type,mode,renew_mode", AI_CUSTOM_CASES)
def test_ai_dispatch_custom_parent_composite_refused(tmp_path, monkeypatch, caplog, action_type, mode, renew_mode):
    db = _open_db(tmp_path / f"ai_c_{action_type}_{mode}_{renew_mode}", migrated=True, add_ccp_kind=_need_ccp(mode))
    try:
        base = _seed_base(db)
        if mode == "legacy_target_comp_sku":
            comp_auto = db.add_product(
                base.cat, f"{CANARY}-ai-ren-sku", 14000,
                is_auto_provision=True, auto_provision_volume_gb=30, provision_server_id=base.sid,
            )
            _mark_composite(db, "products", comp_auto)
            action = _ai_action("finalize_wallet_renewal", f"x{base.leg_cc_id}", comp_auto, renew_mode="full")
        else:
            comp_cb = _seed_composite_item(db, base, mode)
            action = _ai_action(action_type, comp_cb, base.leg_auto_pid, renew_mode=renew_mode)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_ai(router, monkeypatch, action)
        assert fakes.calls == [] and fakes.effects == []
        after = dump(db)
        assert [v for v in after if "ai_" not in v] == [v for v in before if "ai_" not in v]
        assert len(db.get_ai_conversation(BUYER)) == 2
        assert CANARY not in caplog.text
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 6: Positive, sibling-isolation, bidirectional collision, foreign opaque & pre-migration controls
# ---------------------------------------------------------------------------

LIST_CONTROLS = [
    "migrated_legacy_list",
    "collision_test_vs_comp_ccp_and_product",
    "collision_custom_vs_comp_testplan_and_product",
    "collision_pending_custom_vs_comp_product",
    "foreign_owner_list_isolated",
    "premigration_list",
]


@pytest.mark.parametrize("mode", LIST_CONTROLS)
def test_service_list_controls_collisions_isolation_premigration(tmp_path, monkeypatch, caplog, mode):
    migrated = mode != "premigration_list"
    add_ccp = mode in (
        "collision_test_vs_comp_ccp_and_product",
        "collision_custom_vs_comp_testplan_and_product",
        "collision_pending_custom_vs_comp_product",
    )
    db = _open_db(tmp_path / f"lctrl_{mode}", migrated=migrated, add_ccp_kind=add_ccp)
    try:
        base = _seed_base(db)
        expected_cb = None
        if mode == "collision_test_vs_comp_ccp_and_product":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (99, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p99"))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (99, ?, ?, 5, 50, 1, 99, 'composite')", (f"{CANARY}-ccp99", base.sid))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (99, 'Legacy Trial 99', 'lt99', ?, 512, 24, 1, 99, 'legacy')", (base.sid,))
            tcc = db.add_custom_config(BUYER, base.sid, "leg_test_99", 1, 1, "https://sub.example.invalid/lt99", source="test", product_id=99, expires_at="2099-01-01T00:00:00")
            expected_cb = f"mo_v:x{tcc}"
        elif mode == "collision_custom_vs_comp_testplan_and_product":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (88, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p88"))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (88, ?, 'ct88', ?, 512, 24, 1, 88, 'composite')", (f"{CANARY}-tp88", base.sid))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (88, 'Legacy CCP 88', ?, 5, 50, 1, 88, 'legacy')", (base.sid,))
            ccc = db.add_custom_config(BUYER, base.sid, "leg_cust_88", 10, 30, "https://sub.example.invalid/lc88", source="custom_config", product_id=88, expires_at="2099-01-01T00:00:00")
            expected_cb = f"mo_v:x{ccc}"
        elif mode == "collision_pending_custom_vs_comp_product":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (77, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p77"))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (77, 'Legacy CCP 77', ?, 5, 50, 1, 77, 'legacy')", (base.sid,))
            poid = db.create_custom_config_order(BUYER, 10, "pend_leg_77", base.sid, 10000, custom_product_id=77, custom_duration_days=30)
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET product_id=77 WHERE id=?", (poid,))
            expected_cb = f"mo_v:o{poid}"
        elif mode == "foreign_owner_list_isolated":
            _seed_composite_item(db, base, "bank_cfg_product")
            _seed_composite_item(db, base, "origin_order_composite")

        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        uid = FOREIGN if mode == "foreign_owner_list_isolated" else BUYER
        with caplog.at_level("WARNING"):
            events = _invoke_cb(router, "cb_account_orders", "acct:orders", user_id=uid)
        cbs = _flat_callbacks(events)
        if mode == "foreign_owner_list_isolated":
            assert cbs == []
            assert any("شما تاکنون سفارشی ثبت نکرده‌اید." in (e.text or "") for e in events)
            assert CANARY not in str(events) + caplog.text
        else:
            assert f"mo_v:c{base.leg_cid}" in cbs
            assert f"mo_v:x{base.leg_cc_id}" in cbs
            if expected_cb:
                assert expected_cb in cbs
        assert fakes.calls == [] and fakes.effects == [] and dump(db) == before
    finally:
        db.close()


SIBLING_SERVICE_ACTIONS = [
    "view", "refresh", "inquiry", "links", "qr", "history",
    "delete_ask", "delete_confirm_bank", "delete_confirm_custom",
    "cut_ask", "cut_confirm", "toggle",
    "autorenew", "rename_ask", "rename_receive",
    "transfer_ask", "transfer_receive", "transfer_confirm",
]


@pytest.mark.parametrize("action", SIBLING_SERVICE_ACTIONS)
def test_service_actions_sibling_legacy_exact(tmp_path, monkeypatch, action):
    db = _open_db(tmp_path / f"sib_svc_{action}", migrated=True)
    try:
        base = _seed_base(db)
        _seed_composite_item(db, base, "bank_cfg_product")
        _seed_composite_item(db, base, "origin_order_composite")
        _seed_composite_item(db, base, "test_plan_inactive")
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        x_cb = f"x{base.leg_cc_id}"
        c_cb = f"c{base.leg_cid}"

        if action in READ_HANDLERS:
            fn_name, prefix, with_bot = READ_HANDLERS[action]
            events = _invoke_cb(router, fn_name, f"{prefix}:{x_cb}", with_bot=with_bot)
            assert events and "composite" not in str(events).lower()
            if action == "history":
                assert fakes.history_reads == [base.leg_cc_id]
        elif action == "delete_ask":
            events = _invoke_cb(router, "cb_my_orders_delete_ask", f"mo_del:{x_cb}")
            assert f"mo_delok:{x_cb}" in _flat_callbacks(events)
        elif action == "delete_confirm_bank":
            events = _invoke_cb(router, "cb_my_orders_delete_confirm", f"mo_delok:{c_cb}")
            assert db.get_config_by_id(base.leg_cid) is None
            assert ("delete_owned_config", base.leg_cid, BUYER) in fakes.effects
        elif action == "delete_confirm_custom":
            events = _invoke_cb(router, "cb_my_orders_delete_confirm", f"mo_delok:{x_cb}")
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER) is None
            assert ("delete_remote", "leg_custom_1") in fakes.effects
        elif action == "cut_ask":
            events = _invoke_cb(router, "cb_service_cut_ask", f"svc_cut:{x_cb}")
            assert f"svc_cutok:{x_cb}" in _flat_callbacks(events)
        elif action == "cut_confirm":
            events = _invoke_cb(router, "cb_service_cut_confirm", f"svc_cutok:{x_cb}")
            assert ("revoke_remote", "leg_custom_1") in fakes.effects
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER)["subscription_url"] == "https://sub.example.invalid/replaced-p8"
        elif action == "toggle":
            events = _invoke_cb(router, "cb_service_toggle", f"svc_toggle:{x_cb}")
            assert ("set_enabled_remote", "leg_custom_1", False) in fakes.effects
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER)["enabled"] == 0
        elif action == "autorenew":
            events = _invoke_cb(router, "cb_service_autorenew_toggle", f"svc_autorenew:{x_cb}")
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER)["auto_renew"] == 1
        elif action == "rename_ask":
            events, st, data = _invoke_cb(router, "cb_service_rename_ask", f"svc_rename:{x_cb}", with_state=True)
            assert st == ServiceRenameFlow.waiting_suffix.state and data["cb_id"] == x_cb
        elif action == "rename_receive":
            events, st, data = _invoke_msg(
                router, "service_rename_receive", "renamed_ok",
                init_state=ServiceRenameFlow.waiting_suffix, init_data={"cb_id": x_cb},
            )
            assert st is None and db.get_custom_config_owned(base.leg_cc_id, BUYER)["display_name"] == "renamed_ok"
        elif action == "transfer_ask":
            events, st, data = _invoke_cb(router, "cb_service_transfer_ask", f"svc_transfer:{x_cb}", with_state=True)
            assert st == ServiceTransferFlow.waiting_target_id.state and data["cb_id"] == x_cb
        elif action == "transfer_receive":
            events, st, data = _invoke_msg(
                router, "service_transfer_receive", str(OTHER_USER),
                init_state=ServiceTransferFlow.waiting_target_id, init_data={"cb_id": x_cb},
            )
            assert st is None and f"svc_transok:{x_cb}:{OTHER_USER}" in _flat_callbacks(events)
        elif action == "transfer_confirm":
            events = _invoke_cb(router, "cb_service_transfer_confirm", f"svc_transok:{x_cb}:{OTHER_USER}")
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER) is None
            assert db.get_custom_config_owned(base.leg_cc_id, OTHER_USER) is not None
        else:
            raise ValueError(action)
    finally:
        db.close()


COLLISION_ACTION_CASES = [
    ("test_vs_comp", "view"),
    ("test_vs_comp", "delete_confirm"),
    ("test_vs_comp", "cut_ask"),
    ("test_vs_comp", "toggle"),
    ("test_vs_comp", "autorenew"),
    ("test_vs_comp", "transfer_confirm"),
    ("test_vs_comp", "ai_qr"),
    ("test_vs_comp", "ai_renew"),
    ("custom_vs_comp", "view"),
    ("custom_vs_comp", "delete_confirm"),
    ("custom_vs_comp", "autorenew"),
    ("custom_vs_comp", "ai_renew"),
]


@pytest.mark.parametrize("direction,action", COLLISION_ACTION_CASES)
def test_service_and_ai_bidirectional_numeric_id_collisions(tmp_path, monkeypatch, direction, action):
    db = _open_db(tmp_path / f"coll_{direction}_{action}", migrated=True, add_ccp_kind=True)
    try:
        base = _seed_base(db)
        if direction == "test_vs_comp":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (99, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p99"))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (99, ?, ?, 5, 50, 1, 99, 'composite')", (f"{CANARY}-ccp99", base.sid))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (99, 'Legacy Trial 99', 'lt99', ?, 512, 24, 1, 99, 'legacy')", (base.sid,))
            cc_id = db.add_custom_config(BUYER, base.sid, "leg_test_99", 1, 1, "https://sub.example.invalid/lt99", source="test", product_id=99, expires_at="2099-01-01T00:00:00")
        else:
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (88, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p88"))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (88, ?, 'ct88', ?, 512, 24, 1, 88, 'composite')", (f"{CANARY}-tp88", base.sid))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (88, 'Legacy CCP 88', ?, 5, 50, 1, 88, 'legacy')", (base.sid,))
            cc_id = db.add_custom_config(BUYER, base.sid, "leg_cust_88", 10, 30, "https://sub.example.invalid/lc88", source="custom_config", product_id=88, expires_at="2099-01-01T00:00:00")

        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        x_cb = f"x{cc_id}"
        if action == "view":
            events = _invoke_cb(router, "cb_my_orders_view", f"mo_v:{x_cb}")
            assert any(e.kind == "edit_text" for e in events) and "composite" not in str(events).lower()
        elif action == "delete_confirm":
            events = _invoke_cb(router, "cb_my_orders_delete_confirm", f"mo_delok:{x_cb}")
            assert db.get_custom_config_owned(cc_id, BUYER) is None
        elif action in ("cut_ask", "toggle", "autorenew", "transfer_confirm"):
            if direction == "test_vs_comp":
                if action == "cut_ask":
                    events = _invoke_cb(router, "cb_service_cut_ask", f"svc_cut:{x_cb}")
                elif action == "toggle":
                    events = _invoke_cb(router, "cb_service_toggle", f"svc_toggle:{x_cb}")
                elif action == "autorenew":
                    events = _invoke_cb(router, "cb_service_autorenew_toggle", f"svc_autorenew:{x_cb}")
                else:
                    events = _invoke_cb(router, "cb_service_transfer_confirm", f"svc_transok:{x_cb}:{OTHER_USER}")
                assert len(events) == 1 and events[0].text == "این قابلیت برای کانفیگ تست در دسترس نیست."
                assert "composite" not in (events[0].text or "").lower()
            else:
                events = _invoke_cb(router, "cb_service_autorenew_toggle", f"svc_autorenew:{x_cb}")
                assert db.get_custom_config_owned(cc_id, BUYER)["auto_renew"] == 1
        elif action == "ai_qr":
            events, _, _ = _invoke_ai(router, monkeypatch, _ai_action("send_service_qr", x_cb, base.leg_auto_pid))
            assert any(e.kind == "send_photo" for e in events)
        elif action == "ai_renew":
            events, _, _ = _invoke_ai(router, monkeypatch, _ai_action("finalize_wallet_renewal", x_cb, base.leg_auto_pid))
            if direction == "test_vs_comp":
                assert any("این قابلیت برای کانفیگ تست در دسترس نیست" in (e.text or "") for e in events)
                assert fakes.effects == []
            else:
                assert any(e[0] == "approve_renewal_order" for e in fakes.effects)
        else:
            raise ValueError(action)
    finally:
        db.close()


FOREIGN_ACTION_CASES = [
    ("bank", "view"),
    ("bank", "delete_confirm"),
    ("custom", "delete_confirm"),
    ("custom", "cut_confirm"),
    ("custom", "toggle"),
    ("custom", "autorenew"),
    ("custom", "rename_ask"),
    ("custom", "transfer_confirm"),
    ("bank", "ai_delete"),
    ("custom", "ai_renew"),
]


@pytest.mark.parametrize("target_kind,action", FOREIGN_ACTION_CASES)
def test_service_and_ai_foreign_owner_opaque(tmp_path, monkeypatch, caplog, target_kind, action):
    db = _open_db(tmp_path / f"for_{target_kind}_{action}", migrated=True)
    try:
        base = _seed_base(db)
        comp_cb = _seed_composite_item(
            db, base, "bank_cfg_product" if target_kind == "bank" else "origin_order_composite"
        )
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        with caplog.at_level("WARNING"):
            if action == "view":
                events = _invoke_cb(router, "cb_my_orders_view", f"mo_v:{comp_cb}", user_id=FOREIGN)
            elif action == "delete_confirm":
                events = _invoke_cb(router, "cb_my_orders_delete_confirm", f"mo_delok:{comp_cb}", user_id=FOREIGN)
            elif action == "cut_confirm":
                events = _invoke_cb(router, "cb_service_cut_confirm", f"svc_cutok:{comp_cb}", user_id=FOREIGN)
            elif action == "toggle":
                events = _invoke_cb(router, "cb_service_toggle", f"svc_toggle:{comp_cb}", user_id=FOREIGN)
            elif action == "autorenew":
                events = _invoke_cb(router, "cb_service_autorenew_toggle", f"svc_autorenew:{comp_cb}", user_id=FOREIGN)
            elif action == "rename_ask":
                events, _, _ = _invoke_cb(router, "cb_service_rename_ask", f"svc_rename:{comp_cb}", user_id=FOREIGN, with_state=True)
            elif action == "transfer_confirm":
                events = _invoke_cb(router, "cb_service_transfer_confirm", f"svc_transok:{comp_cb}:{OTHER_USER}", user_id=FOREIGN)
            elif action == "ai_delete":
                events, _, _ = _invoke_ai(router, monkeypatch, _ai_action("delete_service", comp_cb, base.leg_auto_pid), user_id=FOREIGN)
            elif action == "ai_renew":
                events, _, _ = _invoke_ai(router, monkeypatch, _ai_action("finalize_wallet_renewal", comp_cb, base.leg_auto_pid), user_id=FOREIGN)
            else:
                raise ValueError(action)
        assert events
        assert "composite" not in str(events).lower()
        assert CANARY not in str(events) + caplog.text
        assert fakes.calls == []
        if not (target_kind == "bank" and action == "delete_confirm"):
            assert fakes.effects == []
        after = dump(db)
        if action.startswith("ai_"):
            assert [v for v in after if "ai_" not in v] == [v for v in before if "ai_" not in v]
        else:
            assert after == before
    finally:
        db.close()


@pytest.mark.parametrize("action_type", ALL_AI_SERVICE_ACTIONS)
def test_ai_dispatch_sibling_legacy_exact(tmp_path, monkeypatch, action_type):
    db = _open_db(tmp_path / f"sib_ai_{action_type}", migrated=True)
    try:
        base = _seed_base(db)
        _seed_composite_item(db, base, "bank_cfg_product")
        _seed_composite_item(db, base, "origin_order_composite")
        _seed_composite_item(db, base, "test_plan_inactive")
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        x_cb = f"x{base.leg_cc_id}"
        events, _, _ = _invoke_ai(router, monkeypatch, _ai_action(action_type, x_cb, base.leg_auto_pid))
        if action_type == "finalize_wallet_renewal":
            assert any(e[0] == "approve_renewal_order" for e in fakes.effects)
            assert db.get_wallet_credit(BUYER) == 38000
        elif action_type == "toggle_auto_renew":
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER)["auto_renew"] == 1
        elif action_type == "toggle_service_enabled":
            assert ("set_enabled_remote", "leg_custom_1", True) in fakes.effects
        elif action_type == "rename_service":
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER)["display_name"] == "renamed_ok"
        elif action_type == "send_service_qr":
            assert any(e.kind == "send_photo" for e in events)
        elif action_type == "send_individual_configs":
            assert any("vless://synthetic-p8" in (e.text or "") for e in events)
        elif action_type == "regenerate_service_access":
            assert f"svc_cutok:{x_cb}" in _flat_callbacks(events)
        elif action_type == "transfer_service":
            assert f"svc_transok:{x_cb}:{OTHER_USER}" in _flat_callbacks(events)
        elif action_type == "delete_service":
            assert f"mo_delok:{x_cb}" in _flat_callbacks(events)
    finally:
        db.close()


@pytest.mark.parametrize("group", ["list_and_reads", "mutations_and_delete", "ai_dispatch"])
def test_service_and_ai_premigration_schema(tmp_path, monkeypatch, group):
    db = _open_db(tmp_path / f"premig_{group}", migrated=False)
    try:
        base = _seed_base(db)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        x_cb = f"x{base.leg_cc_id}"
        c_cb = f"c{base.leg_cid}"
        if group == "list_and_reads":
            events = _invoke_cb(router, "cb_account_orders", "acct:orders")
            assert f"mo_v:{c_cb}" in _flat_callbacks(events) and f"mo_v:{x_cb}" in _flat_callbacks(events)
            events = _invoke_cb(router, "cb_my_orders_view", f"mo_v:{x_cb}")
            assert any(e.kind == "edit_text" for e in events)
        elif group == "mutations_and_delete":
            _invoke_cb(router, "cb_service_autorenew_toggle", f"svc_autorenew:{x_cb}")
            assert db.get_custom_config_owned(base.leg_cc_id, BUYER)["auto_renew"] == 1
            _invoke_cb(router, "cb_my_orders_delete_confirm", f"mo_delok:{c_cb}")
            assert db.get_config_by_id(base.leg_cid) is None
        elif group == "ai_dispatch":
            events, _, _ = _invoke_ai(router, monkeypatch, _ai_action("send_service_qr", x_cb, base.leg_auto_pid))
            assert any(e.kind == "send_photo" for e in events)
            _invoke_ai(router, monkeypatch, _ai_action("finalize_wallet_renewal", x_cb, base.leg_auto_pid))
            assert any(e[0] == "approve_renewal_order" for e in fakes.effects)
    finally:
        db.close()
