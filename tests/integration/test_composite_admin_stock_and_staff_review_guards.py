"""T050-CG-P10: Admin stock-add & non-owner pending-order review guard tests (tasks T050 / T052).

Closes Astra findings.tsv:10-15 across all 6 admin callers:
- admin_panel/server.py:3253 api_add_configs (POST /api/products/{product_id}/configs)
- handlers_admin.py:1286 cb_admin_add_configs (adm_add_configs)
- handlers_admin.py:1303 cb_pick_product_for_configs (adm_addcfg_prod:<pid>)
- handlers_admin.py:1317 process_add_configs (AdminAddConfigs.waiting_links)
- handlers_admin.py:1740 cb_admin_pending_orders (adm_pending_orders)
- handlers_admin.py:1751 cb_view_order (view_order:<oid>)

Preserves:
- Ordinary legacy bank stock addition on web and Telegram
- Ordinary legacy staff pending-order review
- FR-005 / FR-014 main-owner manual-payment review exception on main bot
- Bidirectional numeric ID collisions and pre-migration schemas (SC-012)

All tests run on real composite.migrations.migrate v1 schemas, optional
custom_config_products.service_kind schemas, and unmigrated pre-migration
schemas without monkeypatching DB row readers.
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import shutil
from types import SimpleNamespace

import httpx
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
import handlers_admin
from composite import migrations
from states import AdminAddConfigs
from tests._harness.legacy_web import load_admin_panel, session_cookie
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
STAFF_ADMIN = 9101
STAFF_MID = 9102
STAFF_SUPPORT = 9103
NON_ADMIN = 9199
BUYER = 5501

WEB_LINK_CANARY = "vless://SECRET-P10-WEB-CANARY@node.invalid:443"
TG_LINK_CANARY = "vless://SECRET-P10-TG-CANARY@node.invalid:443"
RECEIPT_PHOTO_CANARY = "SECRET-P10-RECEIPT-PHOTO"
RECEIPT_DOC_CANARY = "SECRET-P10-RECEIPT-DOC"


def _table_cols(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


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


def _state_snapshot(state):
    return (asyncio.run(state.get_state()), asyncio.run(state.get_data()))


def _seed_base(db: database.Database, *, migrated: bool, add_ccp_kind: bool) -> dict:
    db.add_admin(STAFF_ADMIN, "admin")
    db.add_admin(STAFF_MID, "mid")
    db.add_admin(STAFF_SUPPORT, "support")
    db.add_or_update_user(BUYER, "buyer5501", "Buyer")
    db.add_or_update_user(NON_ADMIN, "user9199", "User")

    web_owner_id = db.create_web_admin("owner_p10", "synthetic-hash", role="owner")
    web_catalog_id = db.create_web_admin("staff_cat_p10", "synthetic-hash", role="admin", permissions=["catalog"])
    web_nocat_id = db.create_web_admin("staff_nocat_p10", "synthetic-hash", role="support", permissions=["tickets"])

    sid = db.add_panel_server(
        "Panel P10",
        "3xui",
        "https://panel.example.invalid",
        "fake-user",
        "fake-password",
    )
    cat = db.add_category("Catalog P10")
    leg_bank_pid = db.add_product(cat, "Legacy Stock Plan", 10000)
    db.add_configs(leg_bank_pid, ["vless://existing-dup@node.invalid:443"])
    leg_ccp_id = db.create_custom_config_product("Legacy Custom Prod", sid, min_gb=5, max_gb=100)
    leg_tp_id = db.create_test_config_plan("Legacy Test Plan", "tleg", sid, 512, 24)

    comp_bank_pid = None
    comp_ccp_id = None
    comp_tp_inactive = None
    if migrated:
        comp_bank_pid = db.add_product(cat, "Composite Plan P10", 15000)
        _mark_composite(db, "products", comp_bank_pid)
        comp_tp_inactive = db.create_test_config_plan("Composite Inactive Test", "tci", sid, 512, 24)
        _mark_composite(db, "test_config_plans", comp_tp_inactive)
        db.update_test_config_plan(comp_tp_inactive, is_active=0)
        if add_ccp_kind:
            comp_ccp_id = db.create_custom_config_product("Composite Custom Prod", sid, min_gb=5, max_gb=100)
            _mark_composite(db, "custom_config_products", comp_ccp_id)

    return {
        "web_owner_id": web_owner_id,
        "web_catalog_id": web_catalog_id,
        "web_nocat_id": web_nocat_id,
        "sid": sid,
        "cat": cat,
        "leg_bank_pid": leg_bank_pid,
        "leg_ccp_id": leg_ccp_id,
        "leg_tp_id": leg_tp_id,
        "comp_bank_pid": comp_bank_pid,
        "comp_ccp_id": comp_ccp_id,
        "comp_tp_inactive": comp_tp_inactive,
    }


def _build_template_db(tpl_dir: Path, *, migrated: bool, add_ccp_kind: bool) -> tuple[Path, dict]:
    tpl_dir.mkdir(parents=True, exist_ok=True)
    db_path = tpl_dir / "template.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    if migrated:
        db.close()
        pre = tpl_dir / "pre_upgrade"
        pre.mkdir(exist_ok=True)
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre,
                base_dir=tpl_dir,
            ),
            expected_release="001-composite-subscriptions-p10",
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
    ids = _seed_base(db, migrated=migrated, add_ccp_kind=add_ccp_kind)
    with db._get_conn() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    return db_path, ids


@pytest.fixture(scope="module")
def _db_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p10-db-templates")
    return {
        (True, False): _build_template_db(root / "mig", migrated=True, add_ccp_kind=False),
        (True, True): _build_template_db(root / "mig_ccp", migrated=True, add_ccp_kind=True),
        (False, False): _build_template_db(root / "premig", migrated=False, add_ccp_kind=False),
    }


def _open_env(
    tmp_path: Path,
    templates: dict[tuple[bool, bool], tuple[Path, dict]],
    *,
    migrated: bool = True,
    add_ccp_kind: bool = False,
) -> SimpleNamespace:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "main.db"
    tpl_path, ids = templates[(migrated, add_ccp_kind)]
    shutil.copyfile(tpl_path, db_path)
    db = database.Database(str(db_path))
    return SimpleNamespace(db=db, **ids)


def _create_pending_composite_order(
    s: SimpleNamespace,
    shape: str,
    *,
    receipt: str = "photo",
) -> int:
    db = s.db
    if shape == "order_marked":
        oid = db.create_order(BUYER, s.leg_bank_pid, 10000)
        _mark_composite(db, "orders", oid)
    elif shape == "ordinary_product":
        oid = db.create_order(BUYER, s.comp_bank_pid, 15000)
    elif shape == "custom_ccp":
        oid = db.create_custom_config_order(
            BUYER, 15, "cust_ccp_p10", s.sid, 6000, custom_product_id=s.comp_ccp_id, custom_duration_days=30
        )
    elif shape == "renewal_custom_origin":
        orig = db.create_custom_config_order(
            BUYER, 12, "ren_orig_p10", s.sid, 5000, custom_product_id=s.leg_ccp_id, custom_duration_days=30
        )
        assert db.approve_custom_config_order(orig)
        _mark_composite(db, "orders", orig)
        ccid = db.add_custom_config(
            BUYER, s.sid, "ren_orig_p10", 12, 30, "https://sub.example.invalid/p10-orig",
            order_id=orig, source="custom_config", product_id=s.leg_ccp_id,
        )
        oid = db.create_renewal_order(BUYER, "custom", ccid, "full", 12, 30, 5000, 0)
    elif shape == "renewal_bank_cfg_product":
        db.add_configs(s.comp_bank_pid, ["https://sub.example.invalid/p10-bank-comp"])
        with db._get_conn() as conn:
            cid = conn.execute(
                "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1",
                (s.comp_bank_pid,),
            ).fetchone()["id"]
        orig = db.create_order(BUYER, s.leg_bank_pid, 10000)
        assert db.approve_order(orig, cid)
        oid = db.create_renewal_order(BUYER, "config", cid, "time", 0, 30, 3000, 0)
    elif shape == "renewal_test_plan_inactive":
        ccid = db.add_custom_config(
            BUYER, s.sid, "ren_tp_p10", 1, 1, "https://sub.example.invalid/p10-tp",
            order_id=None, source="test", product_id=s.comp_tp_inactive,
        )
        oid = db.create_renewal_order(BUYER, "custom", ccid, "time", 0, 15, 2000, 0)
    else:
        raise ValueError(shape)

    if receipt == "photo":
        db.set_order_receipt(oid, RECEIPT_PHOTO_CANARY, "photo")
    elif receipt == "document":
        db.set_order_receipt(oid, RECEIPT_DOC_CANARY, "document")
    return oid


def _create_pending_legacy_order(s: SimpleNamespace, *, receipt: str = "photo") -> int:
    oid = s.db.create_order(BUYER, s.leg_bank_pid, 10000)
    if receipt == "photo":
        s.db.set_order_receipt(oid, "leg-receipt-photo", "photo")
    elif receipt == "document":
        s.db.set_order_receipt(oid, "leg-receipt-doc", "document")
    return oid


def _actor_spec(actor: str) -> tuple[int, bool]:
    if actor == "owner":
        return OWNER, True
    if actor == "main_admin":
        return STAFF_ADMIN, True
    if actor == "main_mid":
        return STAFF_MID, True
    if actor == "main_support":
        return STAFF_SUPPORT, True
    if actor == "reseller_owner":
        return OWNER, False
    raise ValueError(actor)


# ===========================================================================
# 1. Web Admin POST /api/products/{product_id}/configs (admin_panel/server.py:3253)
# ===========================================================================

@pytest.mark.parametrize("actor", ["owner", "staff_catalog"])
def test_web_api_add_configs_composite_product_refused(tmp_path, monkeypatch, _db_templates, caplog, actor):
    s = _open_env(tmp_path, _db_templates)
    try:
        web = load_admin_panel(tmp_path)
        monkeypatch.setattr(web.MAIN_TENANT, "db", s.db)

        effects: list[tuple] = []
        orig_add = s.db.add_configs
        orig_audit = s.db.log_admin_action

        def spy_add(pid, links):
            effects.append(("add_configs", pid, list(links)))
            return orig_add(pid, links)

        def spy_audit(*args):
            effects.append(("log_admin_action", args))
            return orig_audit(*args)

        monkeypatch.setattr(s.db, "add_configs", spy_add)
        monkeypatch.setattr(s.db, "log_admin_action", spy_audit)

        aid, uname, role = (
            (s.web_owner_id, "owner_p10", "owner")
            if actor == "owner"
            else (s.web_catalog_id, "staff_cat_p10", "admin")
        )
        cookie = session_cookie(web.ADMIN_PANEL_SECRET, aid, uname, role)
        before = dump(s.db)

        async def do_post():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
                base_url="http://panel.test",
            ) as client:
                return await client.post(
                    f"/api/products/{s.comp_bank_pid}/configs",
                    headers={"Cookie": f"panel_session={cookie}"},
                    json={"links": f"{WEB_LINK_CANARY}\nvless://SECRET-P10-WEB-2@node.invalid:443"},
                )

        with caplog.at_level(logging.DEBUG):
            resp = asyncio.run(do_post())

        assert resp.status_code == 403
        assert "composite" in resp.json()["detail"].lower()
        assert effects == []
        assert dump(s.db) == before
        assert "SECRET-P10-WEB" not in resp.text and "SECRET-P10-WEB" not in caplog.text
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "case_name",
    [
        "owner_legacy_with_composite_sibling",
        "staff_catalog_legacy",
        "staff_no_catalog_denied",
        "collision_legacy_product_vs_comp_ccp_and_testplan",
        "premigration_legacy",
    ],
)
def test_web_api_add_configs_legacy_and_controls(tmp_path, monkeypatch, _db_templates, case_name):
    migrated = case_name != "premigration_legacy"
    add_ccp = case_name == "collision_legacy_product_vs_comp_ccp_and_testplan"
    s = _open_env(tmp_path, _db_templates, migrated=migrated, add_ccp_kind=add_ccp)
    try:
        target_pid = s.leg_bank_pid
        if case_name == "collision_legacy_product_vs_comp_ccp_and_testplan":
            col_id = max(s.comp_bank_pid, s.comp_ccp_id, s.comp_tp_inactive) + 5
            with s.db._get_conn() as conn:
                conn.execute(
                    "INSERT INTO products (id, category_id, name, price, service_kind) VALUES (?, ?, 'Col Leg Prod', 9000, 'legacy')",
                    (col_id, s.cat),
                )
                conn.execute(
                    "INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, service_kind) "
                    "VALUES (?, 'Col Comp CCP', ?, 5, 100, 'composite')",
                    (col_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) "
                    "VALUES (?, 'Col Comp TP', 'ctp', ?, 512, 24, 1, 99, 'composite')",
                    (col_id, s.sid),
                )
            target_pid = col_id

        web = load_admin_panel(tmp_path)
        monkeypatch.setattr(web.MAIN_TENANT, "db", s.db)

        effects: list[tuple] = []
        orig_add = s.db.add_configs
        orig_audit = s.db.log_admin_action

        def spy_add(pid, links):
            effects.append(("add_configs", pid, list(links)))
            return orig_add(pid, links)

        def spy_audit(*args):
            effects.append(("log_admin_action", args))
            return orig_audit(*args)

        monkeypatch.setattr(s.db, "add_configs", spy_add)
        monkeypatch.setattr(s.db, "log_admin_action", spy_audit)

        if case_name == "staff_catalog_legacy":
            aid, uname, role = s.web_catalog_id, "staff_cat_p10", "admin"
        elif case_name == "staff_no_catalog_denied":
            aid, uname, role = s.web_nocat_id, "staff_nocat_p10", "support"
        else:
            aid, uname, role = s.web_owner_id, "owner_p10", "owner"

        cookie = session_cookie(web.ADMIN_PANEL_SECRET, aid, uname, role)
        payload = "vless://existing-dup@node.invalid:443\nvless://new-leg-1@node.invalid:443\nvless://new-leg-2@node.invalid:443"
        before = dump(s.db)

        async def do_post():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
                base_url="http://panel.test",
            ) as client:
                return await client.post(
                    f"/api/products/{target_pid}/configs",
                    headers={"Cookie": f"panel_session={cookie}"},
                    json={"links": payload},
                )

        resp = asyncio.run(do_post())
        if case_name == "staff_no_catalog_denied":
            assert resp.status_code == 403 and effects == [] and dump(s.db) == before
            return

        assert resp.status_code == 200
        expected_added = 2 if target_pid == s.leg_bank_pid else 2
        expected_dups = 1
        assert resp.json() == {"added": expected_added, "duplicates": expected_dups}
        assert [e[0] for e in effects] == ["add_configs", "log_admin_action"]
        assert effects[1][1] == (
            aid,
            "configs_add",
            f"2 لینک به محصول #{target_pid} (پنل وب - {uname})",
            "product",
            target_pid,
        )
        unused = [r["link"] for r in s.db.get_unused_configs(target_pid)]
        assert "vless://new-leg-1@node.invalid:443" in unused
        assert "vless://new-leg-2@node.invalid:443" in unused
    finally:
        s.db.close()


# ===========================================================================
# 2. Telegram Admin Stock-Add Callers (handlers_admin.py:1286, 1303, 1317)
# ===========================================================================

@pytest.mark.parametrize("catalog_mode", ["mixed", "only_composite"])
@pytest.mark.parametrize("actor_id", [OWNER, STAFF_ADMIN])
def test_tg_admin_add_configs_menu_excludes_composite(tmp_path, _db_templates, caplog, catalog_mode, actor_id):
    s = _open_env(tmp_path, _db_templates)
    try:
        if catalog_mode == "only_composite":
            with s.db._get_conn() as conn:
                conn.execute("DELETE FROM configs WHERE product_id=?", (s.leg_bank_pid,))
                conn.execute("DELETE FROM products WHERE id=?", (s.leg_bank_pid,))

        router = handlers_admin.create_admin_router(s.db, is_main_bot=True)
        fn = find_handler(router, "callback_query", "cb_admin_add_configs")
        state = make_state(actor_id)
        before = dump(s.db)

        log = TelegramLog()
        user = FakeUser(actor_id)
        msg = FakeMessage(log, actor_id, from_user=user)
        call = FakeCallbackQuery(log, user, "adm_add_configs", msg)

        with caplog.at_level(logging.INFO):
            asyncio.run(fn(call, state))

        cbs = _flat_callbacks(log.events)
        assert f"adm_addcfg_prod:{s.comp_bank_pid}" not in cbs
        assert dump(s.db) == before
        if catalog_mode == "mixed":
            assert f"adm_addcfg_prod:{s.leg_bank_pid}" in cbs
            assert _state_snapshot(state)[0] == AdminAddConfigs.waiting_product.state
            assert any("composite" in r.getMessage().lower() for r in caplog.records)
        else:
            assert cbs == []
            assert len(log.events) == 1 and log.events[0].kind == "callback_answer" and log.events[0].show_alert
            assert "composite" in (log.events[0].text or "").lower()
            assert _state_snapshot(state) == (None, {})
    finally:
        s.db.close()


@pytest.mark.parametrize("actor_id", [OWNER, STAFF_ADMIN])
def test_tg_pick_product_for_configs_composite_refused(tmp_path, _db_templates, actor_id):
    s = _open_env(tmp_path, _db_templates)
    try:
        router = handlers_admin.create_admin_router(s.db, is_main_bot=True)
        fn = find_handler(router, "callback_query", "cb_pick_product_for_configs")
        state = make_state(actor_id)
        asyncio.run(state.set_state(AdminAddConfigs.waiting_product))
        asyncio.run(state.set_data({"sentinel": "keep-pick"}))
        st_before = _state_snapshot(state)
        before = dump(s.db)

        log = TelegramLog()
        user = FakeUser(actor_id)
        msg = FakeMessage(log, actor_id, from_user=user)
        call = FakeCallbackQuery(log, user, f"adm_addcfg_prod:{s.comp_bank_pid}", msg)
        asyncio.run(fn(call, state))

        assert len(log.events) == 1
        assert log.events[0].kind == "callback_answer" and log.events[0].show_alert
        assert "composite" in (log.events[0].text or "").lower()
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


@pytest.mark.parametrize("actor_id", [OWNER, STAFF_ADMIN])
def test_tg_process_add_configs_composite_refused(tmp_path, monkeypatch, _db_templates, caplog, actor_id):
    s = _open_env(tmp_path, _db_templates)
    try:
        effects: list[tuple] = []
        orig_add = s.db.add_configs

        def spy_add(pid, links):
            effects.append(("add_configs", pid, list(links)))
            return orig_add(pid, links)

        monkeypatch.setattr(s.db, "add_configs", spy_add)

        router = handlers_admin.create_admin_router(s.db, is_main_bot=True)
        fn = find_handler(router, "message", "process_add_configs")
        state = make_state(actor_id)
        asyncio.run(state.set_state(AdminAddConfigs.waiting_links))
        asyncio.run(state.set_data({"sentinel": "keep-links", "product_id": s.comp_bank_pid}))
        st_before = _state_snapshot(state)
        before = dump(s.db)

        log = TelegramLog()
        user = FakeUser(actor_id)
        msg = FakeMessage(
            log,
            actor_id,
            from_user=user,
            text=f"{TG_LINK_CANARY}\nvless://SECRET-P10-TG-2@node.invalid:443",
        )
        with caplog.at_level(logging.DEBUG):
            asyncio.run(fn(msg, state))

        assert effects == []
        assert len(log.events) == 1 and log.events[0].kind == "message_answer"
        assert "composite" in (log.events[0].text or "").lower()
        assert "اضافه شد" not in (log.events[0].text or "")
        assert "SECRET-P10-TG" not in (log.events[0].text or "") and "SECRET-P10-TG" not in caplog.text
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "control_case",
    [
        "menu_legacy_with_sibling",
        "pick_legacy",
        "process_legacy_with_dup",
        "menu_mid_denied",
        "menu_support_denied",
        "menu_limited_reseller_denied",
        "collision_legacy_product_pick_and_process",
        "premigration_full_flow",
    ],
)
def test_tg_stock_add_legacy_roles_collisions_premigration(tmp_path, _db_templates, control_case):
    migrated = control_case != "premigration_full_flow"
    add_ccp = control_case == "collision_legacy_product_pick_and_process"
    s = _open_env(tmp_path, _db_templates, migrated=migrated, add_ccp_kind=add_ccp)
    try:
        is_main = control_case != "menu_limited_reseller_denied"
        router = handlers_admin.create_admin_router(s.db, is_main_bot=is_main)
        fn_menu = find_handler(router, "callback_query", "cb_admin_add_configs")
        fn_pick = find_handler(router, "callback_query", "cb_pick_product_for_configs")
        fn_proc = find_handler(router, "message", "process_add_configs")

        if control_case == "menu_legacy_with_sibling":
            state = make_state(OWNER)
            log = TelegramLog()
            u = FakeUser(OWNER)
            asyncio.run(fn_menu(FakeCallbackQuery(log, u, "adm_add_configs", FakeMessage(log, OWNER, from_user=u)), state))
            assert f"adm_addcfg_prod:{s.leg_bank_pid}" in _flat_callbacks(log.events)
            assert _state_snapshot(state)[0] == AdminAddConfigs.waiting_product.state

        elif control_case == "pick_legacy":
            state = make_state(STAFF_ADMIN)
            asyncio.run(state.set_state(AdminAddConfigs.waiting_product))
            log = TelegramLog()
            u = FakeUser(STAFF_ADMIN)
            asyncio.run(fn_pick(FakeCallbackQuery(log, u, f"adm_addcfg_prod:{s.leg_bank_pid}", FakeMessage(log, STAFF_ADMIN, from_user=u)), state))
            assert _state_snapshot(state) == (AdminAddConfigs.waiting_links.state, {"product_id": s.leg_bank_pid})

        elif control_case == "process_legacy_with_dup":
            state = make_state(OWNER)
            asyncio.run(state.set_state(AdminAddConfigs.waiting_links))
            asyncio.run(state.set_data({"product_id": s.leg_bank_pid}))
            log = TelegramLog()
            u = FakeUser(OWNER)
            msg = FakeMessage(
                log, OWNER, from_user=u,
                text="vless://existing-dup@node.invalid:443\nvless://tg-leg-1@node.invalid:443\nvless://tg-leg-2@node.invalid:443",
            )
            asyncio.run(fn_proc(msg, state))
            assert _state_snapshot(state) == (None, {})
            assert "✅ 2 لینک" in log.events[0].text and "تعداد 1 کانفیگ تکراری" in log.events[0].text
            assert s.db.count_available_configs(s.leg_bank_pid) == 3

        elif control_case in ("menu_mid_denied", "menu_support_denied"):
            actor = STAFF_MID if control_case == "menu_mid_denied" else STAFF_SUPPORT
            state = make_state(actor)
            log = TelegramLog()
            u = FakeUser(actor)
            asyncio.run(fn_menu(FakeCallbackQuery(log, u, "adm_add_configs", FakeMessage(log, actor, from_user=u)), state))
            assert len(log.events) == 1 and log.events[0].show_alert and "مالک و مدیر کامل" in log.events[0].text
            assert _state_snapshot(state) == (None, {})

        elif control_case == "menu_limited_reseller_denied":
            state = make_state(OWNER)
            log = TelegramLog()
            u = FakeUser(OWNER)
            asyncio.run(fn_menu(FakeCallbackQuery(log, u, "adm_add_configs", FakeMessage(log, OWNER, from_user=u)), state))
            assert len(log.events) == 1 and log.events[0].show_alert and "سطح محدود" in log.events[0].text
            assert _state_snapshot(state) == (None, {})

        elif control_case == "collision_legacy_product_pick_and_process":
            col_id = max(s.comp_bank_pid, s.comp_ccp_id, s.comp_tp_inactive) + 7
            with s.db._get_conn() as conn:
                conn.execute(
                    "INSERT INTO products (id, category_id, name, price, service_kind) VALUES (?, ?, 'Col Leg TG', 9000, 'legacy')",
                    (col_id, s.cat),
                )
                conn.execute(
                    "INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, service_kind) "
                    "VALUES (?, 'Col Comp CCP', ?, 5, 100, 'composite')",
                    (col_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) "
                    "VALUES (?, 'Col Comp TP', 'ctp', ?, 512, 24, 1, 99, 'composite')",
                    (col_id, s.sid),
                )
            state = make_state(OWNER)
            asyncio.run(state.set_state(AdminAddConfigs.waiting_product))
            log = TelegramLog()
            u = FakeUser(OWNER)
            asyncio.run(fn_pick(FakeCallbackQuery(log, u, f"adm_addcfg_prod:{col_id}", FakeMessage(log, OWNER, from_user=u)), state))
            assert _state_snapshot(state) == (AdminAddConfigs.waiting_links.state, {"product_id": col_id})
            asyncio.run(fn_proc(FakeMessage(log, OWNER, from_user=u, text="vless://col-leg-tg@node.invalid:443"), state))
            assert s.db.count_available_configs(col_id) == 1 and _state_snapshot(state) == (None, {})

        elif control_case == "premigration_full_flow":
            state = make_state(OWNER)
            log = TelegramLog()
            u = FakeUser(OWNER)
            asyncio.run(fn_menu(FakeCallbackQuery(log, u, "adm_add_configs", FakeMessage(log, OWNER, from_user=u)), state))
            assert f"adm_addcfg_prod:{s.leg_bank_pid}" in _flat_callbacks(log.events)
            asyncio.run(fn_pick(FakeCallbackQuery(log, u, f"adm_addcfg_prod:{s.leg_bank_pid}", FakeMessage(log, OWNER, from_user=u)), state))
            assert _state_snapshot(state) == (AdminAddConfigs.waiting_links.state, {"product_id": s.leg_bank_pid})
            asyncio.run(fn_proc(FakeMessage(log, OWNER, from_user=u, text="vless://premig-tg@node.invalid:443"), state))
            assert s.db.count_available_configs(s.leg_bank_pid) == 2 and _state_snapshot(state) == (None, {})
    finally:
        s.db.close()


# ===========================================================================
# 3. Non-Owner Pending-Order Review (handlers_admin.py:1740, 1751)
# ===========================================================================

@pytest.mark.parametrize(
    "actor,shape,queue_mode",
    [
        # Mixed queue across all 4 non-owner actors
        ("main_admin", "order_marked", "mixed"),
        ("main_mid", "order_marked", "mixed"),
        ("main_support", "order_marked", "mixed"),
        ("reseller_owner", "order_marked", "mixed"),
        # Mixed queue across all 5 parent/typed order shapes
        ("main_admin", "ordinary_product", "mixed"),
        ("main_admin", "custom_ccp", "mixed"),
        ("main_admin", "renewal_custom_origin", "mixed"),
        ("main_admin", "renewal_bank_cfg_product", "mixed"),
        ("main_admin", "renewal_test_plan_inactive", "mixed"),
        ("main_support", "ordinary_product", "mixed"),
        ("main_support", "renewal_bank_cfg_product", "mixed"),
        # Composite-only queue (no legacy orders)
        ("main_admin", "order_marked", "only_composite"),
        ("main_support", "ordinary_product", "only_composite"),
        ("reseller_owner", "order_marked", "only_composite"),
    ],
)
def test_pending_orders_queue_omits_composite_for_non_owner_staff(
    tmp_path, _db_templates, caplog, actor, shape, queue_mode
):
    s = _open_env(tmp_path, _db_templates, add_ccp_kind=(shape == "custom_ccp"))
    try:
        leg_oid = _create_pending_legacy_order(s) if queue_mode == "mixed" else None
        comp_oid = _create_pending_composite_order(s, shape, receipt="photo")

        actor_id, is_main = _actor_spec(actor)
        router = handlers_admin.create_admin_router(s.db, is_main_bot=is_main)
        fn = find_handler(router, "callback_query", "cb_admin_pending_orders")
        before = dump(s.db)

        log = TelegramLog()
        u = FakeUser(actor_id)
        call = FakeCallbackQuery(log, u, "adm_pending_orders", FakeMessage(log, actor_id, from_user=u))

        with caplog.at_level(logging.INFO):
            asyncio.run(fn(call))

        cbs = _flat_callbacks(log.events)
        assert f"view_order:{comp_oid}" not in cbs
        assert "SECRET-P10" not in caplog.text and all("SECRET-P10" not in (e.text or "") for e in log.events)
        assert dump(s.db) == before
        if queue_mode == "mixed":
            assert f"view_order:{leg_oid}" in cbs
            assert any("composite" in r.getMessage().lower() for r in caplog.records)
        else:
            assert cbs == []
            assert len(log.events) == 1 and log.events[0].kind == "callback_answer" and log.events[0].show_alert
            assert "سفارش در انتظاری وجود ندارد." in (log.events[0].text or "")
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "actor,shape,receipt",
    [
        # All 4 non-owner actors x order_marked (photo)
        ("main_admin", "order_marked", "photo"),
        ("main_mid", "order_marked", "photo"),
        ("main_support", "order_marked", "photo"),
        ("reseller_owner", "order_marked", "photo"),
        # main_admin x remaining 5 composite order shapes (photo)
        ("main_admin", "ordinary_product", "photo"),
        ("main_admin", "custom_ccp", "photo"),
        ("main_admin", "renewal_custom_origin", "photo"),
        ("main_admin", "renewal_bank_cfg_product", "photo"),
        ("main_admin", "renewal_test_plan_inactive", "photo"),
        # main_support x remaining 5 composite order shapes (document)
        ("main_support", "ordinary_product", "document"),
        ("main_support", "custom_ccp", "document"),
        ("main_support", "renewal_custom_origin", "document"),
        ("main_support", "renewal_bank_cfg_product", "document"),
        ("main_support", "renewal_test_plan_inactive", "document"),
        # No-receipt and mixed actor/media combinations
        ("main_admin", "order_marked", "none"),
        ("main_mid", "ordinary_product", "none"),
        ("main_mid", "renewal_bank_cfg_product", "photo"),
        ("reseller_owner", "ordinary_product", "document"),
        ("reseller_owner", "custom_ccp", "photo"),
        ("reseller_owner", "renewal_custom_origin", "none"),
    ],
)
def test_view_order_refuses_composite_for_non_owner_staff(
    tmp_path, _db_templates, caplog, actor, shape, receipt
):
    s = _open_env(tmp_path, _db_templates, add_ccp_kind=(shape == "custom_ccp"))
    try:
        comp_oid = _create_pending_composite_order(s, shape, receipt=receipt)
        actor_id, is_main = _actor_spec(actor)
        router = handlers_admin.create_admin_router(s.db, is_main_bot=is_main)
        fn = find_handler(router, "callback_query", "cb_view_order")
        before = dump(s.db)

        log = TelegramLog()
        bot = RecordingBot(log)
        u = FakeUser(actor_id)
        call = FakeCallbackQuery(log, u, f"view_order:{comp_oid}", FakeMessage(log, actor_id, from_user=u))

        with caplog.at_level(logging.DEBUG):
            asyncio.run(fn(call, bot))

        assert len(log.events) == 1
        assert log.events[0].kind == "callback_answer" and log.events[0].show_alert
        assert "composite" in (log.events[0].text or "").lower()
        assert not any(e.kind in ("send_photo", "send_document", "message_answer") for e in log.events)
        assert not any(cb.startswith(("order_approve:", "order_reject:")) for cb in _flat_callbacks(log.events))
        assert "SECRET-P10" not in (log.events[0].text or "") and "SECRET-P10" not in caplog.text
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 4. Owner Manual-Payment Exception & Staff Legacy Controls (PASS on prod & ref)
# ===========================================================================

@pytest.mark.parametrize(
    "entry,shape,receipt",
    [
        # Main-owner queue retains composite orders alongside legacy orders (4)
        ("queue", "order_marked", "photo"),
        ("queue", "ordinary_product", "photo"),
        ("queue", "custom_ccp", "photo"),
        ("queue", "renewal_custom_origin", "photo"),
        # Main-owner view retains receipt/caption + approve/reject controls (6)
        ("view", "order_marked", "photo"),
        ("view", "order_marked", "document"),
        ("view", "order_marked", "none"),
        ("view", "ordinary_product", "photo"),
        ("view", "custom_ccp", "photo"),
        ("view", "renewal_custom_origin", "photo"),
    ],
)
def test_owner_manual_payment_exception_preserved(tmp_path, _db_templates, entry, shape, receipt):
    """FR-005 / FR-014: main-bot OWNER keeps pending-queue visibility and detail/receipt review for composites."""
    s = _open_env(tmp_path, _db_templates, add_ccp_kind=(shape == "custom_ccp"))
    try:
        leg_oid = _create_pending_legacy_order(s)
        comp_oid = _create_pending_composite_order(s, shape, receipt=receipt)
        router = handlers_admin.create_admin_router(s.db, is_main_bot=True)
        before = dump(s.db)

        log = TelegramLog()
        bot = RecordingBot(log)
        u = FakeUser(OWNER)

        if entry == "queue":
            fn = find_handler(router, "callback_query", "cb_admin_pending_orders")
            asyncio.run(fn(FakeCallbackQuery(log, u, "adm_pending_orders", FakeMessage(log, OWNER, from_user=u))))
            cbs = _flat_callbacks(log.events)
            assert f"view_order:{comp_oid}" in cbs and f"view_order:{leg_oid}" in cbs
        else:
            fn = find_handler(router, "callback_query", "cb_view_order")
            asyncio.run(fn(FakeCallbackQuery(log, u, f"view_order:{comp_oid}", FakeMessage(log, OWNER, from_user=u)), bot))
            expected_kind = "send_photo" if receipt == "photo" else ("send_document" if receipt == "document" else "message_answer")
            assert [e.kind for e in log.events] == [expected_kind, "callback_answer"]
            assert callback_rows(log.events[0].reply_markup) == [[f"order_approve:{comp_oid}", f"order_reject:{comp_oid}"]]
            assert f"سفارش #{comp_oid}" in (log.events[0].text or "")
        assert dump(s.db) == before
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "case_name",
    [
        "queue_main_admin_legacy",
        "queue_reseller_owner_legacy",
        "view_main_admin_photo",
        "view_main_mid_document",
        "view_main_support_none",
        "view_reseller_owner_photo",
        "non_admin_queue_denied",
        "non_admin_view_denied",
        "collision_custom_order_vs_comp_product",
        "collision_renewal_test_vs_comp_ccp",
        "premigration_staff_queue_and_view",
    ],
)
def test_staff_legacy_pending_orders_and_collisions_preserved(tmp_path, _db_templates, case_name):
    migrated = case_name != "premigration_staff_queue_and_view"
    add_ccp = case_name.startswith("collision_")
    s = _open_env(tmp_path, _db_templates, migrated=migrated, add_ccp_kind=add_ccp)
    try:
        if case_name == "collision_custom_order_vs_comp_product":
            oid = s.db.create_custom_config_order(
                BUYER, 10, "col_leg_cust", s.sid, 5000, custom_product_id=s.leg_ccp_id, custom_duration_days=30
            )
            with s.db._get_conn() as conn:
                conn.execute("UPDATE orders SET product_id=? WHERE id=?", (s.comp_bank_pid, oid))
            s.db.set_order_receipt(oid, "col-leg-photo", "photo")
            actor_id, is_main = STAFF_ADMIN, True
        elif case_name == "collision_renewal_test_vs_comp_ccp":
            col_id = max(s.leg_tp_id, s.comp_ccp_id, s.comp_bank_pid) + 9
            with s.db._get_conn() as conn:
                conn.execute(
                    "INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) "
                    "VALUES (?, 'Col Leg TP', 'clt', ?, 512, 24, 1, 99, 'legacy')",
                    (col_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, service_kind) "
                    "VALUES (?, 'Col Comp CCP', ?, 5, 100, 'composite')",
                    (col_id, s.sid),
                )
            ccid = s.db.add_custom_config(
                BUYER, s.sid, "col_leg_tp_p10", 1, 1, "https://sub.example.invalid/col-tp",
                source="test", product_id=col_id,
            )
            oid = s.db.create_renewal_order(BUYER, "custom", ccid, "time", 0, 10, 2000, 0)
            s.db.set_order_receipt(oid, "col-ren-photo", "photo")
            actor_id, is_main = STAFF_ADMIN, True
        else:
            receipt = "document" if case_name == "view_main_mid_document" else ("none" if case_name == "view_main_support_none" else "photo")
            oid = _create_pending_legacy_order(s, receipt=receipt)
            if case_name in ("queue_reseller_owner_legacy", "view_reseller_owner_photo"):
                actor_id, is_main = OWNER, False
            elif case_name == "view_main_mid_document":
                actor_id, is_main = STAFF_MID, True
            elif case_name == "view_main_support_none":
                actor_id, is_main = STAFF_SUPPORT, True
            elif case_name.startswith("non_admin_"):
                actor_id, is_main = NON_ADMIN, True
            else:
                actor_id, is_main = STAFF_ADMIN, True

        router = handlers_admin.create_admin_router(s.db, is_main_bot=is_main)
        fn_q = find_handler(router, "callback_query", "cb_admin_pending_orders")
        fn_v = find_handler(router, "callback_query", "cb_view_order")
        log = TelegramLog()
        bot = RecordingBot(log)
        u = FakeUser(actor_id)

        if case_name == "non_admin_queue_denied":
            asyncio.run(fn_q(FakeCallbackQuery(log, u, "adm_pending_orders", FakeMessage(log, actor_id, from_user=u))))
            assert len(log.events) == 1 and log.events[0].kind == "callback_answer" and _flat_callbacks(log.events) == []
            return
        if case_name == "non_admin_view_denied":
            asyncio.run(fn_v(FakeCallbackQuery(log, u, f"view_order:{oid}", FakeMessage(log, actor_id, from_user=u)), bot))
            assert len(log.events) == 1 and log.events[0].kind == "callback_answer"
            return

        if case_name.startswith("queue_") or case_name == "premigration_staff_queue_and_view":
            asyncio.run(fn_q(FakeCallbackQuery(log, u, "adm_pending_orders", FakeMessage(log, actor_id, from_user=u))))
            assert f"view_order:{oid}" in _flat_callbacks(log.events)
            if case_name.startswith("queue_"):
                return

        log2 = TelegramLog()
        bot2 = RecordingBot(log2)
        asyncio.run(fn_v(FakeCallbackQuery(log2, u, f"view_order:{oid}", FakeMessage(log2, actor_id, from_user=u)), bot2))
        expected_kind = (
            "send_document"
            if case_name == "view_main_mid_document"
            else ("message_answer" if case_name == "view_main_support_none" else "send_photo")
        )
        assert [e.kind for e in log2.events] == [expected_kind, "callback_answer"]
        assert callback_rows(log2.events[0].reply_markup) == [[f"order_approve:{oid}", f"order_reject:{oid}"]]
    finally:
        s.db.close()
