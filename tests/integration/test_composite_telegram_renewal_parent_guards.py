"""T050-CG-P09: handlers_user.py Telegram renewal flow parent-record resolution guard tests (tasks T050 / T052 / T053).

Closes Astra findings.tsv:45-57 and Neon Gap 4b across all 13 Telegram renewal callers:
- cb_service_renew_start (L3545)
- receive_renewal_amount (L3606)
- cb_service_renew_pick (L3648)
- _process_renewal_order (L3463)
- cb_pay_card2card_renewal (L3704, preserving FR-005/FR-014 manual full-renewal details exception)
- cb_pay_card_auto_renewal (L3721)
- cb_pay_crypto_renewal (L3740)
- cb_pay_abangateway_renewal (L3767)
- cb_pay_blupal_renewal (L3796)
- cb_pay_noapay_renewal (L3825)
- cb_pay_customgw_renewal (L3854)
- receive_customgw_phone_renewal (L3879)
- receive_renewal_receipt (L3919)

All tests run on real composite.migrations.migrate v1 schemas (products, orders,
test_config_plans carry real service_kind; configs and custom_configs have NO
service_kind column; renewal orders themselves remain service_kind='legacy' with
product_id=0), optional custom_config_products.service_kind schemas, and
unmigrated pre-migration schemas (zero service_kind columns), without monkeypatching
DB row readers.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery,
    FakeFile,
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
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 5401
FOREIGN = 5403


def _table_cols(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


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
            expected_release="001-composite-subscriptions-p9",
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
    seeded = _seed_base(db, migrated=migrated, add_ccp_kind=add_ccp_kind)
    ids = {k: v for k, v in vars(seeded).items() if k != "db"}
    with db._get_conn() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    return db_path, ids


@pytest.fixture(scope="module")
def _db_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p9-db-templates")
    return {
        (True, False): _build_template_db(root / "mig", migrated=True, add_ccp_kind=False),
        (True, True): _build_template_db(root / "mig_ccp", migrated=True, add_ccp_kind=True),
        (False, False): _build_template_db(root / "premig", migrated=False, add_ccp_kind=False),
    }


def _open_db(
    tmp_path: Path,
    templates: dict[tuple[bool, bool], tuple[Path, dict]],
    *,
    migrated: bool = True,
    add_ccp_kind: bool = False,
) -> tuple[database.Database, dict]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "main.db"
    tpl_path, ids = templates[(migrated, add_ccp_kind)]
    shutil.copyfile(tpl_path, db_path)
    db = database.Database(str(db_path))
    if migrated:
        assert "service_kind" in _table_cols(db, "products")
        assert "service_kind" in _table_cols(db, "orders")
        assert "service_kind" in _table_cols(db, "test_config_plans")
        assert "service_kind" not in _table_cols(db, "configs")
        assert "service_kind" not in _table_cols(db, "custom_configs")
        if add_ccp_kind:
            assert "service_kind" in _table_cols(db, "custom_config_products")
        else:
            assert "service_kind" not in _table_cols(db, "custom_config_products")
    else:
        assert "service_kind" not in _table_cols(db, "products")
    return db, ids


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


def _extract_process_renewal_order(router):
    fn = find_handler(router, "message", "receive_renewal_amount")
    cells = dict(zip(fn.__code__.co_freevars, fn.__closure__ or ()))
    assert "_process_renewal_order" in cells
    return cells["_process_renewal_order"].cell_contents


def _state_snapshot(state):
    return (asyncio.run(state.get_state()), asyncio.run(state.get_data()))


def _install_spies(monkeypatch, db: database.Database) -> SimpleNamespace:
    calls: list[tuple] = []
    effects: list[tuple] = []
    invoices: list[tuple] = []
    reads: list[str] = []

    class FakeProvider:
        async def get_user(self, username: str):
            calls.append(("get_user", username))
            return PanelUserResult(username, f"https://sub.example.invalid/live-{username}")

        async def get_user_usage(self, username: str):
            calls.append(("usage", username))
            return {"status": "active"}

    def fake_provider(server):
        calls.append(("provider", server["id"]))
        return FakeProvider()

    async def fake_fetch(url: str):
        calls.append(("fetch", url))
        return {"ok": False}

    monkeypatch.setattr(handlers_user, "get_provider", fake_provider)
    monkeypatch.setattr(handlers_user, "fetch_sub_info", fake_fetch)

    async def fake_execute_renewal(db_arg, order):
        assert db_arg is db
        effects.append(("execute_renewal", order["id"]))
        return "synthetic renewal completed"

    monkeypatch.setattr(handlers_user, "execute_renewal", fake_execute_renewal)

    for method in (
        "add_wallet_credit",
        "create_renewal_order",
        "approve_renewal_order",
        "reject_order",
        "set_order_receipt",
        "set_order_admin_message",
    ):
        orig = getattr(db, method)

        def _wrap(*args, _m=method, _o=orig, **kwargs):
            effects.append((_m, *args))
            return _o(*args, **kwargs)

        monkeypatch.setattr(db, method, _wrap)

    orig_all_products = db.get_all_products

    def spy_all_products():
        reads.append("get_all_products")
        return orig_all_products()

    monkeypatch.setattr(db, "get_all_products", spy_all_products)

    orig_discount = db.get_early_full_renewal_discount_settings

    def spy_discount():
        reads.append("get_early_full_renewal_discount_settings")
        return orig_discount()

    monkeypatch.setattr(db, "get_early_full_renewal_discount_settings", spy_discount)

    for entry in ("crypto", "abangateway", "blupal", "noapay"):
        mod = getattr(handlers_user, f"{entry}_payment")

        async def _inv(db_arg, *args, _entry=entry, **kw):
            invoices.append((_entry, db_arg is db, args, kw))
            if _entry == "crypto":
                return {"invoice_url": "https://pay.example.invalid/p9-crypto"}
            key = "invoice_token" if _entry == "noapay" else "invoice_id"
            return {key: f"sel-{_entry}", "payment_url": f"https://pay.example.invalid/p9-{_entry}"}

        monkeypatch.setattr(mod, "create_invoice_for", _inv)

    async def _cgw_inv(db_arg, *args, **kw):
        invoices.append(("customgw", db_arg is db, args, kw))
        return {"invoice_url": "https://pay.example.invalid/p9-customgw"}

    monkeypatch.setattr(handlers_user.custom_gateway_payment, "create_invoice_for", _cgw_inv)

    return SimpleNamespace(calls=calls, effects=effects, invoices=invoices, reads=reads)


def _seed_base(db: database.Database, *, migrated: bool = True, add_ccp_kind: bool = False) -> SimpleNamespace:
    db.add_or_update_user(BUYER, "buyer5401", "Buyer")
    db.add_or_update_user(FOREIGN, "foreign5403", "Foreign")
    db.add_wallet_credit(BUYER, 50000)
    db.add_wallet_credit(FOREIGN, 50000)
    db.set_setting("renewal_price_per_gb", "1000")
    db.set_setting("renewal_price_per_day", "500")
    db.set_setting("card_to_card_enabled", "1")
    db.set_setting("card_to_card_auto_enabled", "1")
    db.set_setting("card_number", "FAKE-CARD-P9")
    db.set_setting("card_holder", "Synthetic Holder P9")
    db.set_setting("card_msg_autodelete_seconds", "0")
    db.set_setting("card_to_card_auto_timeout_minutes", "19")
    db.set_setting("miniapp_tenant_id", "synthetic-main-p9")
    db.create_card_to_card_card("FAKE-CARD-P9", "Synthetic Holder P9", "Synthetic Bank P9")

    sid = db.add_panel_server(
        "Panel P9",
        "3xui",
        "https://panel.example.invalid",
        "fake-user",
        "fake-password",
    )
    cat = db.add_category("Catalog P9")
    leg_bank_pid = db.add_product(cat, "Legacy Bank Plan", 10000)
    leg_auto_pid = db.add_product(
        cat,
        "Legacy Full Renewal",
        6000,
        is_auto_provision=True,
        auto_provision_volume_gb=15,
        provision_server_id=sid,
        duration_days=30,
    )
    leg_ccp_id = db.create_custom_config_product("Legacy Custom Product", sid, min_gb=5, max_gb=100)
    leg_tp_id = db.create_test_config_plan("Legacy Test Plan", "tleg", sid, 512, 24)

    comp_bank_pid = None
    comp_auto_pid = None
    comp_ccp_id = None
    comp_tp_active = None
    comp_tp_inactive = None
    if migrated:
        comp_bank_pid = db.add_product(cat, "Composite Bank Plan", 15000)
        _mark_composite(db, "products", comp_bank_pid)
        comp_auto_pid = db.add_product(
            cat,
            "Composite Auto Renewal",
            9000,
            is_auto_provision=True,
            auto_provision_volume_gb=25,
            provision_server_id=sid,
            duration_days=30,
        )
        _mark_composite(db, "products", comp_auto_pid)
        comp_tp_active = db.create_test_config_plan("Composite Active Test", "tca", sid, 512, 24)
        _mark_composite(db, "test_config_plans", comp_tp_active)
        comp_tp_inactive = db.create_test_config_plan("Composite Inactive Test", "tci", sid, 512, 24)
        _mark_composite(db, "test_config_plans", comp_tp_inactive)
        db.update_test_config_plan(comp_tp_inactive, is_active=0)
        if add_ccp_kind:
            comp_ccp_id = db.create_custom_config_product("Composite Custom Product", sid, min_gb=5, max_gb=100)
            _mark_composite(db, "custom_config_products", comp_ccp_id)

    # Always seed legacy siblings for Buyer alongside any composite target
    soon = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    leg_cc_id = db.add_custom_config(
        BUYER,
        sid,
        "legacy_cc_p9",
        10,
        30,
        "https://sub.example.invalid/legacy-cc-p9",
        source="custom_config",
        product_id=leg_ccp_id,
        expires_at=soon,
    )
    db.add_configs(leg_bank_pid, ["https://sub.example.invalid/legacy-bank-p9"])
    with db._get_conn() as conn:
        leg_cid = conn.execute(
            "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1",
            (leg_bank_pid,),
        ).fetchone()["id"]
    leg_oid = db.create_order(BUYER, leg_bank_pid, 10000)
    assert db.approve_order(leg_oid, leg_cid)

    gid_direct = db.create_custom_gateway(
        "gw_direct_p9", "Direct GW P9", {"require_customer_phone": False}, enabled=True
    )
    gid_phone = db.create_custom_gateway(
        "gw_phone_p9", "Phone GW P9", {"require_customer_phone": True}, enabled=True
    )

    return SimpleNamespace(
        db=db,
        sid=sid,
        cat=cat,
        leg_bank_pid=leg_bank_pid,
        leg_auto_pid=leg_auto_pid,
        leg_ccp_id=leg_ccp_id,
        leg_tp_id=leg_tp_id,
        comp_bank_pid=comp_bank_pid,
        comp_auto_pid=comp_auto_pid,
        comp_ccp_id=comp_ccp_id,
        comp_tp_active=comp_tp_active,
        comp_tp_inactive=comp_tp_inactive,
        leg_cc_id=leg_cc_id,
        leg_cid=leg_cid,
        leg_oid=leg_oid,
        gid_direct=gid_direct,
        gid_phone=gid_phone,
    )


def _create_bank_target(s: SimpleNamespace, mode: str) -> tuple[str, int]:
    """Create a bank config whose ONLY composite marker is on its parent product or originating order."""
    db = s.db
    if mode in ("bank_cfg_product", "bank_disabled_cfg_product"):
        db.add_configs(s.comp_bank_pid, [f"https://sub.example.invalid/{mode}"])
        with db._get_conn() as conn:
            cid = conn.execute(
                "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1",
                (s.comp_bank_pid,),
            ).fetchone()["id"]
        oid = db.create_order(BUYER, s.leg_bank_pid, 10000)
        assert db.approve_order(oid, cid)
        if mode == "bank_disabled_cfg_product":
            with db._get_conn() as conn:
                conn.execute("UPDATE configs SET is_disabled=1 WHERE id=?", (cid,))
        return f"c{cid}", cid

    if mode == "bank_cfg_origin_order":
        db.add_configs(s.leg_bank_pid, ["https://sub.example.invalid/bank-origin-1", "https://sub.example.invalid/bank-origin-2"])
        with db._get_conn() as conn:
            rows = conn.execute(
                "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 2",
                (s.leg_bank_pid,),
            ).fetchall()
            cid_first, cid_second = rows[1]["id"], rows[0]["id"]
        oid = db.create_order(BUYER, s.leg_bank_pid, 20000, quantity=2)
        assert db.approve_order(oid, [cid_first, cid_second])
        # Second config of multi-qty order: configs.order_id == oid, orders.config_id == cid_first != cid_second
        _mark_composite(db, "orders", oid)
        return f"c{cid_second}", cid_second

    if mode == "bank_order_product":
        db.add_configs(s.leg_bank_pid, ["https://sub.example.invalid/bank-rev-ord"])
        with db._get_conn() as conn:
            cid = conn.execute(
                "SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1",
                (s.leg_bank_pid,),
            ).fetchone()["id"]
        oid = db.create_order(BUYER, s.comp_bank_pid, 15000)
        assert db.approve_order(oid, cid)
        # Keep only reverse orders.config_id -> configs link (configs.order_id = NULL)
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (cid,))
        return f"c{cid}", cid

    raise ValueError(mode)


def _create_custom_target(s: SimpleNamespace, mode: str) -> tuple[str, int]:
    """Create a custom_configs row whose ONLY composite marker is on its parent product/test plan/origin order."""
    db = s.db
    soon = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    if mode == "origin_order_composite":
        oid = db.create_custom_config_order(
            BUYER, 12, "orig_comp_p9", s.sid, 5000, custom_product_id=s.leg_ccp_id, custom_duration_days=30
        )
        assert db.approve_custom_config_order(oid)
        _mark_composite(db, "orders", oid)
        ccid = db.add_custom_config(
            BUYER, s.sid, "orig_comp_p9", 12, 30, "https://sub.example.invalid/orig-comp",
            order_id=oid, source="custom_config", product_id=s.leg_ccp_id, expires_at=soon,
        )
        return f"x{ccid}", ccid

    if mode == "origin_order_product":
        oid = db.create_order(BUYER, s.comp_auto_pid, 9000)
        assert db.approve_custom_config_order(oid)
        ccid = db.add_custom_config(
            BUYER, s.sid, "orig_prod_p9", 25, 30, "https://sub.example.invalid/orig-prod",
            order_id=oid, source="auto_provision", product_id=None, expires_at=soon,
        )
        return f"x{ccid}", ccid

    if mode == "origin_order_ccp":
        oid = db.create_custom_config_order(
            BUYER, 14, "orig_ccp_p9", s.sid, 5500, custom_product_id=s.comp_ccp_id, custom_duration_days=30
        )
        assert db.approve_custom_config_order(oid)
        ccid = db.add_custom_config(
            BUYER, s.sid, "orig_ccp_p9", 14, 30, "https://sub.example.invalid/orig-ccp",
            order_id=oid, source="custom_config", product_id=None, expires_at=soon,
        )
        return f"x{ccid}", ccid

    if mode == "ccp_parent":
        ccid = db.add_custom_config(
            BUYER, s.sid, "ccp_parent_p9", 16, 30, "https://sub.example.invalid/ccp-parent",
            order_id=None, source="custom_config", product_id=s.comp_ccp_id, expires_at=soon,
        )
        return f"x{ccid}", ccid

    if mode == "test_plan_active":
        ccid = db.add_custom_config(
            BUYER, s.sid, "tp_act_p9", 1, 1, "https://sub.example.invalid/tp-act",
            order_id=None, source="test", product_id=s.comp_tp_active, expires_at=soon,
        )
        return f"x{ccid}", ccid

    if mode == "test_plan_inactive":
        ccid = db.add_custom_config(
            BUYER, s.sid, "tp_inact_p9", 1, 1, "https://sub.example.invalid/tp-inact",
            order_id=None, source="test", product_id=s.comp_tp_inactive, expires_at=soon,
        )
        return f"x{ccid}", ccid

    raise ValueError(mode)


def _create_target(s: SimpleNamespace, mode: str) -> tuple[str, str, int]:
    if mode.startswith("bank_"):
        cb_id, tid = _create_bank_target(s, mode)
        return "config", cb_id, tid
    cb_id, tid = _create_custom_target(s, mode)
    return "custom", cb_id, tid


def _make_pending_renewal(
    db: database.Database,
    target_kind: str,
    target_id: int,
    mode: str,
    *,
    base_price: int = 3000,
    wallet_used: int = 1000,
    user_id: int = BUYER,
) -> int:
    add_vol = 15 if mode in ("full", "volume") else 0
    add_days = 30 if mode in ("full", "time") else 0
    oid = db.create_renewal_order(user_id, target_kind, target_id, mode, add_vol, add_days, base_price, wallet_used)
    row = db.get_order(oid)
    assert row["product_id"] == 0 and row["is_renewal"] == 1
    if "service_kind" in row.keys():
        assert row["service_kind"] == "legacy"
    return oid


def _seed_gateway_invoice_row(db: database.Database, entry: str, order_id: int, user_id: int = BUYER) -> int | None:
    if entry == "crypto":
        return None
    create = getattr(db, f"create_{entry}_invoice")
    return create(f"sel-{entry}", "order", order_id, user_id, 2000, 20000)


def _setup_env(
    tmp_path: Path,
    monkeypatch,
    templates: dict[tuple[bool, bool], tuple[Path, dict]],
    *,
    migrated: bool = True,
    add_ccp_kind: bool = False,
):
    db, ids = _open_db(tmp_path, templates, migrated=migrated, add_ccp_kind=add_ccp_kind)
    s = SimpleNamespace(db=db, **ids)
    spies = _install_spies(monkeypatch, db)
    router = handlers_user.create_user_router(db)
    return s, spies, router


def _set_wallet(db: database.Database, user_id: int, target_amount: int) -> None:
    cur = db.get_wallet_credit(user_id)
    if cur != target_amount:
        db.add_wallet_credit(user_id, target_amount - cur)


VISIBLE_BANK_MODES = ["bank_cfg_product", "bank_cfg_origin_order", "bank_order_product"]
ALL_BANK_MODES = VISIBLE_BANK_MODES + ["bank_disabled_cfg_product"]
CUSTOM_MODES = [
    "origin_order_composite",
    "origin_order_product",
    "origin_order_ccp",
    "ccp_parent",
    "test_plan_active",
    "test_plan_inactive",
]
ALL_PARENT_MODES = ALL_BANK_MODES + CUSTOM_MODES
CCP_MODES = {"origin_order_ccp", "ccp_parent"}


# ===========================================================================
# 1. cb_service_renew_start (L3545) — parent-composite target & real SKU menu
# ===========================================================================

@pytest.mark.parametrize(
    "target_mode,renew_mode",
    [(m, "time") for m in VISIBLE_BANK_MODES]
    + [(m, rm) for m in CUSTOM_MODES for rm in ("full", "volume", "time")],
)
def test_renew_start_parent_composite_refused(tmp_path, monkeypatch, _db_templates, target_mode, renew_mode):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        _, cb_id, _ = _create_target(s, target_mode)
        state = make_state(BUYER)
        spies.effects.clear()
        spies.reads.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, f"svc_renew:{renew_mode}:{cb_id}", msg)
        fn = find_handler(router, "callback_query", "cb_service_renew_start")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(call, state))

        assert log.events == []
        assert spies.effects == [] and spies.reads == []
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


@pytest.mark.parametrize("menu_case", ["mixed", "only_composite"])
def test_renew_start_full_menu_filters_real_composite_product(tmp_path, monkeypatch, _db_templates, menu_case):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        if menu_case == "only_composite":
            with s.db._get_conn() as conn:
                conn.execute("UPDATE products SET is_active=0 WHERE id=?", (s.leg_auto_pid,))
        state = make_state(BUYER)
        before = dump(s.db)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, f"svc_renew:full:x{s.leg_cc_id}", msg)
        fn = find_handler(router, "callback_query", "cb_service_renew_start")
        asyncio.run(fn(call, state))

        cbs = _flat_callbacks(log.events)
        assert f"svc_renew_pick:full:x{s.leg_cc_id}:{s.comp_auto_pid}" not in cbs
        if menu_case == "mixed":
            assert f"svc_renew_pick:full:x{s.leg_cc_id}:{s.leg_auto_pid}" in cbs
        else:
            assert len(log.events) == 1 and log.events[0].show_alert
            assert "پلن تمدیدی" in log.events[0].text
            assert cbs == []
        assert _state_snapshot(state) == (None, {})
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 2. receive_renewal_amount (L3606) — direct cb_id & stored FSM target
# ===========================================================================

@pytest.mark.parametrize(
    "target_mode,renew_mode,wallet,link_mode",
    [
        # Direct cb_id & matching target marked: bank (3 modes x 2 wallets = 6)
        *[(m, "time", w, "both") for m in VISIBLE_BANK_MODES for w in (1000, 50000)],
        # Direct cb_id & matching target marked: custom/test (6 modes x 2 wallets = 12, covering both volume & time)
        *[
            (m, "volume" if idx % 2 == 0 else "time", w, "both")
            for idx, m in enumerate(CUSTOM_MODES)
            for w in (1000, 50000)
        ],
        # Persisted FSM target marked while cb_id is legacy sibling (4 cases)
        ("bank_cfg_product", "time", 1000, "stored_only"),
        ("bank_order_product", "time", 50000, "stored_only"),
        ("origin_order_composite", "volume", 1000, "stored_only"),
        ("test_plan_inactive", "time", 50000, "stored_only"),
        # cb_id marked while persisted FSM target is legacy sibling (2 cases)
        ("bank_cfg_product", "time", 1000, "cb_only"),
        ("origin_order_composite", "volume", 50000, "cb_only"),
    ],
)
def test_receive_renewal_amount_parent_composite_refused(
    tmp_path, monkeypatch, _db_templates, target_mode, renew_mode, wallet, link_mode
):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, cb_id, tid = _create_target(s, target_mode)
        _set_wallet(s.db, BUYER, wallet)

        if link_mode == "stored_only":
            fsm_cb_id, fsm_tkind, fsm_tid = f"x{s.leg_cc_id}", tkind, tid
        elif link_mode == "cb_only":
            fsm_cb_id, fsm_tkind, fsm_tid = cb_id, "custom", s.leg_cc_id
        else:
            fsm_cb_id, fsm_tkind, fsm_tid = cb_id, tkind, tid

        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_amount))
        asyncio.run(
            state.set_data(
                {
                    "sentinel": "retain-p9",
                    "renew_mode": renew_mode,
                    "renew_cb_id": fsm_cb_id,
                    "renew_target_kind": fsm_tkind,
                    "renew_target_id": fsm_tid,
                    "renew_rate": 1000,
                }
            )
        )
        spies.effects.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user, text="3")
        fn = find_handler(router, "message", "receive_renewal_amount")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(msg, state))

        assert log.events == []
        assert spies.effects == []
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 3. cb_service_renew_pick (L3648) — parent-composite target & composite SKU
# ===========================================================================

@pytest.mark.parametrize(
    "case_name,target_mode,renew_mode,use_comp_sku,wallet,early_discount",
    [
        # Bank parent-composite with legacy SKU (3)
        ("bank_cfg_product", "bank_cfg_product", "time", False, 1000, False),
        ("bank_cfg_origin_order", "bank_cfg_origin_order", "time", False, 50000, False),
        ("bank_order_product", "bank_order_product", "time", False, 1000, False),
        # Custom/test parent-composite full renewal with legacy SKU (6)
        ("custom_origin_order_early_disc", "origin_order_composite", "full", False, 1000, True),
        ("custom_origin_product", "origin_order_product", "full", False, 50000, False),
        ("custom_origin_ccp", "origin_order_ccp", "full", False, 1000, False),
        ("custom_ccp_parent", "ccp_parent", "full", False, 50000, False),
        ("custom_test_active", "test_plan_active", "full", False, 1000, False),
        ("custom_test_inactive", "test_plan_inactive", "full", False, 50000, False),
        # Custom parent-composite volume & time modes (4)
        ("custom_origin_product_vol", "origin_order_product", "volume", False, 1000, False),
        ("custom_origin_product_time", "origin_order_product", "time", False, 50000, False),
        ("custom_ccp_parent_vol", "ccp_parent", "volume", False, 50000, False),
        ("custom_ccp_parent_time", "ccp_parent", "time", False, 1000, False),
        # Legacy existing service selecting real migrated composite SKU (3)
        ("legacy_custom_comp_sku_partial", None, "full", True, 1000, True),
        ("legacy_custom_comp_sku_fullwallet", None, "full", True, 50000, False),
        ("legacy_bank_comp_sku_time", None, "time", True, 1000, False),
    ],
)
def test_renew_pick_parent_composite_and_sku_refused(
    tmp_path, monkeypatch, _db_templates, case_name, target_mode, renew_mode, use_comp_sku, wallet, early_discount
):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=(target_mode in CCP_MODES))
    try:
        if early_discount:
            s.db.set_early_full_renewal_discount_settings(True, 5, 20)
        if target_mode is not None:
            _, cb_id, _ = _create_target(s, target_mode)
        elif case_name == "legacy_bank_comp_sku_time":
            cb_id = f"c{s.leg_cid}"
        else:
            cb_id = f"x{s.leg_cc_id}"

        sku_id = s.comp_auto_pid if use_comp_sku else s.leg_auto_pid
        _set_wallet(s.db, BUYER, wallet)

        state = make_state(BUYER)
        spies.effects.clear()
        spies.reads.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, f"svc_renew_pick:{renew_mode}:{cb_id}:{sku_id}", msg)
        fn = find_handler(router, "callback_query", "cb_service_renew_pick")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(call, state))

        assert log.events == []
        assert spies.effects == [] and "get_early_full_renewal_discount_settings" not in spies.reads
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 4. _process_renewal_order (L3463) — direct closure invocation
# ===========================================================================

@pytest.mark.parametrize("target_mode", ALL_PARENT_MODES)
def test_process_renewal_order_direct_parent_composite_refused(tmp_path, monkeypatch, _db_templates, target_mode):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, cb_id, tid = _create_target(s, target_mode)
        wallet = 50000 if target_mode in ("bank_cfg_origin_order", "origin_order_product", "test_plan_inactive") else 1000
        _set_wallet(s.db, BUYER, wallet)

        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_amount))
        asyncio.run(state.set_data({"sentinel": "keep-direct"}))
        spies.effects.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        sent: list[tuple] = []

        async def edit_fn(t, **kw):
            sent.append(("edit", t, kw))

        async def send_fn(t, **kw):
            sent.append(("send", t, kw))

        proc = _extract_process_renewal_order(router)
        renew_mode = "time" if tkind == "config" else "full"
        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(
                proc(BUYER, cb_id, renew_mode, tkind, tid, 0 if renew_mode == "time" else 15, 30, 3000, "Plan", state, edit_fn, send_fn)
            )

        assert sent == []
        assert spies.effects == []
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 5. cb_pay_card2card_renewal (L3704) — composite add-ons refused (NG-02)
# ===========================================================================

@pytest.mark.parametrize(
    "target_mode,renew_mode",
    [(m, "time") for m in ALL_BANK_MODES]
    + [(m, rm) for m in CUSTOM_MODES for rm in ("volume", "time")],
)
def test_pay_card2card_renewal_parent_composite_addons_refused(tmp_path, monkeypatch, _db_templates, target_mode, renew_mode):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, _, tid = _create_target(s, target_mode)
        order_id = _make_pending_renewal(s.db, tkind, tid, renew_mode)
        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({"sentinel": "retain-c2c", "order_id": order_id}))
        spies.effects.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, "pay_card2card", msg)
        fn = find_handler(router, "callback_query", "cb_pay_card2card_renewal")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(call, state))

        assert log.events == []
        assert spies.effects == []
        assert s.db.get_pending_card_to_card_invoice_for_ref("order", order_id) is None
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 6. cb_pay_card_auto_renewal (L3721) — all parent-composite modes refused
# ===========================================================================

@pytest.mark.parametrize(
    "target_mode,renew_mode",
    [(m, "time") for m in ALL_BANK_MODES]
    + [(m, "full") for m in CUSTOM_MODES]
    + [("origin_order_composite", "volume"), ("ccp_parent", "time")],
)
def test_pay_card_auto_renewal_parent_composite_refused(tmp_path, monkeypatch, _db_templates, target_mode, renew_mode):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, _, tid = _create_target(s, target_mode)
        order_id = _make_pending_renewal(s.db, tkind, tid, renew_mode)
        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({"sentinel": "retain-auto", "order_id": order_id}))
        spies.effects.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, "pay_card_auto", msg)
        fn = find_handler(router, "callback_query", "cb_pay_card_auto_renewal")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(call, state))

        assert log.events == []
        assert spies.effects == []
        assert s.db.get_pending_card_to_card_invoice_for_ref("order", order_id) is None
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 7. cb_pay_{crypto,abangateway,blupal,noapay}_renewal (L3740-3851)
# ===========================================================================

@pytest.mark.parametrize("entry", ["crypto", "abangateway", "blupal", "noapay"])
@pytest.mark.parametrize("target_mode", ALL_PARENT_MODES)
def test_pay_gateway_invoices_parent_composite_refused(tmp_path, monkeypatch, _db_templates, entry, target_mode):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, _, tid = _create_target(s, target_mode)
        renew_mode = "time" if tkind == "config" else "full"
        order_id = _make_pending_renewal(s.db, tkind, tid, renew_mode)
        _seed_gateway_invoice_row(s.db, entry, order_id)

        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({"sentinel": f"retain-{entry}", "order_id": order_id}))
        spies.effects.clear()
        spies.invoices.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, f"pay_{entry}", msg)
        fn = find_handler(router, "callback_query", f"cb_pay_{entry}_renewal")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(call, state))

        assert log.events == []
        assert spies.invoices == [] and spies.effects == []
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 8. cb_pay_customgw_renewal (L3854) & receive_customgw_phone_renewal (L3879)
# ===========================================================================

@pytest.mark.parametrize(
    "entry_mode,target_mode",
    [("direct", m) for m in ALL_PARENT_MODES]
    + [
        ("prompt", m)
        for m in (
            "bank_cfg_product",
            "bank_order_product",
            "bank_disabled_cfg_product",
            "origin_order_composite",
            "ccp_parent",
            "test_plan_inactive",
        )
    ]
    + [
        ("resume", m)
        for m in (
            "bank_cfg_product",
            "bank_cfg_origin_order",
            "bank_disabled_cfg_product",
            "origin_order_product",
            "origin_order_ccp",
            "test_plan_active",
        )
    ],
)
def test_pay_customgw_and_phone_parent_composite_refused(tmp_path, monkeypatch, _db_templates, entry_mode, target_mode):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, _, tid = _create_target(s, target_mode)
        renew_mode = "time" if tkind == "config" else "full"
        order_id = _make_pending_renewal(s.db, tkind, tid, renew_mode)
        gid = s.gid_direct if entry_mode == "direct" else s.gid_phone

        state = make_state(BUYER)
        if entry_mode == "resume":
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_customgw_phone))
            asyncio.run(state.set_data({"sentinel": "retain-phone", "order_id": order_id, "customgw_gateway_id": gid}))
        else:
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"sentinel": "retain-cgw", "order_id": order_id}))

        transitions: list = []
        orig_set_state = state.set_state

        async def track_state(st=None):
            transitions.append(st.state if hasattr(st, "state") else st)
            await orig_set_state(st)

        monkeypatch.setattr(state, "set_state", track_state)
        spies.effects.clear()
        spies.invoices.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        msg.contact = SimpleNamespace(user_id=BUYER, phone_number="+15550009999")

        if entry_mode == "resume":
            fn = find_handler(router, "message", "receive_customgw_phone_renewal")
            coro = fn(msg, state)
        else:
            call = FakeCallbackQuery(log, user, f"pay_customgw:{gid}", msg)
            fn = find_handler(router, "callback_query", "cb_pay_customgw_renewal")
            coro = fn(call, state)

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(coro)

        assert log.events == []
        assert transitions == []
        assert spies.invoices == [] and spies.effects == []
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 9. receive_renewal_receipt (L3919) — contextless receipt write/forward
# ===========================================================================

@pytest.mark.parametrize(
    "target_mode,media",
    [(m, "photo") for m in ALL_PARENT_MODES]
    + [
        ("bank_cfg_product", "document"),
        ("bank_disabled_cfg_product", "document"),
        ("origin_order_composite", "document"),
        ("test_plan_inactive", "document"),
    ],
)
def test_receive_renewal_receipt_parent_composite_refused(tmp_path, monkeypatch, _db_templates, target_mode, media):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, _, tid = _create_target(s, target_mode)
        renew_mode = "time" if tkind == "config" else "full"
        order_id = _make_pending_renewal(s.db, tkind, tid, renew_mode)

        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({"sentinel": "retain-rcpt", "order_id": order_id}))
        spies.effects.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        bot = RecordingBot(log)
        msg = FakeMessage(
            log,
            BUYER,
            from_user=FakeUser(BUYER),
            photo=[FakeFile("small-p9"), FakeFile("photo-p9")] if media == "photo" else None,
            document=FakeFile("doc-p9") if media == "document" else None,
        )
        fn = find_handler(router, "message", "receive_renewal_receipt")

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(fn(msg, state, bot))

        assert log.events == []
        assert spies.effects == []
        row = s.db.get_order(order_id)
        assert row["receipt_file_id"] is None and row["admin_chat_id"] is None
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


# ===========================================================================
# 10. Positive / control suites (MUST ALL PASS on unmodified production & reference)
# ===========================================================================

@pytest.mark.parametrize(
    "target_mode",
    ["origin_order_composite", "origin_order_product", "origin_order_ccp", "ccp_parent"],
)
def test_pay_card2card_renewal_manual_full_exception_preserved(tmp_path, monkeypatch, _db_templates, target_mode):
    """FR-005 / FR-014: manual full-renewal card details stay allowed for parent-composite custom services."""
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=target_mode in CCP_MODES)
    try:
        tkind, _, tid = _create_target(s, target_mode)
        order_id = _make_pending_renewal(s.db, tkind, tid, "full", base_price=3000, wallet_used=1000)

        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({"sentinel": "keep-manual-full", "order_id": order_id}))
        spies.effects.clear()
        before = dump(s.db)
        st_before = _state_snapshot(state)

        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user)
        call = FakeCallbackQuery(log, user, "pay_card2card", msg)
        fn = find_handler(router, "callback_query", "cb_pay_card2card_renewal")
        asyncio.run(fn(call, state))

        assert [e.kind for e in log.events] == ["callback_answer", "message_answer"]
        text = log.events[1].text
        assert text.startswith("🔄 تمدید کامل")
        assert "FAKE-CARD-P9" in text and "Synthetic Holder P9" in text
        assert "`2000`" in text and "`20000`" in text and "1,000" in text
        assert s.db.get_pending_card_to_card_invoice_for_ref("order", order_id) is None
        assert spies.effects == []
        assert _state_snapshot(state) == st_before
        assert dump(s.db) == before
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "control_case",
    [
        "renew_start_full",
        "renew_start_volume",
        "renew_start_time_bank",
        "amount_partial",
        "amount_full_wallet",
        "pick_full_early_discount",
        "process_direct_legacy",
        "pay_card2card_addon",
        "pay_card_auto",
        "pay_crypto",
        "pay_abangateway",
        "pay_blupal",
        "pay_noapay",
        "pay_customgw_prompt_and_resume",
        "receive_receipt_photo",
    ],
)
def test_renewal_flow_sibling_legacy_exact(tmp_path, monkeypatch, _db_templates, control_case):
    """Legacy services remain fully operational across all 13 callers alongside composite siblings."""
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=True)
    try:
        # Seed composite siblings owned by the same user to ensure sibling isolation
        _create_bank_target(s, "bank_cfg_product")
        _create_custom_target(s, "origin_order_composite")
        _create_custom_target(s, "ccp_parent")
        _create_custom_target(s, "test_plan_inactive")
        spies.effects.clear()
        spies.invoices.clear()

        state = make_state(BUYER)
        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user, text="3")

        if control_case == "renew_start_full":
            call = FakeCallbackQuery(log, user, f"svc_renew:full:x{s.leg_cc_id}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_start")(call, state))
            assert f"svc_renew_pick:full:x{s.leg_cc_id}:{s.leg_auto_pid}" in _flat_callbacks(log.events)

        elif control_case == "renew_start_volume":
            call = FakeCallbackQuery(log, user, f"svc_renew:volume:x{s.leg_cc_id}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_start")(call, state))
            assert _state_snapshot(state)[0] == handlers_user.RenewalFlow.waiting_amount.state
            assert _state_snapshot(state)[1]["renew_target_id"] == s.leg_cc_id

        elif control_case == "renew_start_time_bank":
            call = FakeCallbackQuery(log, user, f"svc_renew:time:c{s.leg_cid}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_start")(call, state))
            assert _state_snapshot(state)[0] == handlers_user.RenewalFlow.waiting_amount.state
            assert _state_snapshot(state)[1]["renew_target_kind"] == "config"
            assert _state_snapshot(state)[1]["renew_target_id"] == s.leg_cid

        elif control_case in ("amount_partial", "amount_full_wallet"):
            wallet = 1000 if control_case == "amount_partial" else 50000
            _set_wallet(s.db, BUYER, wallet)
            spies.effects.clear()
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_amount))
            asyncio.run(
                state.set_data(
                    {
                        "renew_mode": "volume",
                        "renew_cb_id": f"x{s.leg_cc_id}",
                        "renew_target_kind": "custom",
                        "renew_target_id": s.leg_cc_id,
                        "renew_rate": 1000,
                    }
                )
            )
            asyncio.run(find_handler(router, "message", "receive_renewal_amount")(msg, state))
            orders = [o for o in s.db.get_user_orders(BUYER) if o["is_renewal"]]
            assert len(orders) == 1
            if control_case == "amount_partial":
                assert orders[0]["status"] == "pending" and orders[0]["final_price"] == 2000
                assert _state_snapshot(state)[0] == handlers_user.RenewalFlow.waiting_receipt.state
            else:
                assert orders[0]["status"] == "approved" and orders[0]["final_price"] == 0
                assert s.db.get_wallet_credit(BUYER) == 47000

        elif control_case == "pick_full_early_discount":
            s.db.set_early_full_renewal_discount_settings(True, 5, 25)
            _set_wallet(s.db, BUYER, 1000)
            spies.effects.clear()
            call = FakeCallbackQuery(log, user, f"svc_renew_pick:full:x{s.leg_cc_id}:{s.leg_auto_pid}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_pick")(call, state))
            orders = [o for o in s.db.get_user_orders(BUYER) if o["is_renewal"]]
            assert len(orders) == 1 and orders[0]["base_price"] == 4500 and orders[0]["final_price"] == 3500

        elif control_case == "process_direct_legacy":
            _set_wallet(s.db, BUYER, 1000)
            spies.effects.clear()
            sent: list = []

            async def _e(t, **kw):
                sent.append(("e", t))

            async def _s(t, **kw):
                sent.append(("s", t))

            proc = _extract_process_renewal_order(router)
            asyncio.run(proc(BUYER, f"c{s.leg_cid}", "time", "config", s.leg_cid, 0, 10, 3000, "10d", state, _e, _s))
            orders = [o for o in s.db.get_user_orders(BUYER) if o["is_renewal"]]
            assert len(orders) == 1 and orders[0]["final_price"] == 2000
            assert sent and _state_snapshot(state)[0] == handlers_user.RenewalFlow.waiting_receipt.state

        elif control_case == "pay_card2card_addon":
            oid = _make_pending_renewal(s.db, "custom", s.leg_cc_id, "volume")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, "pay_card2card", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_pay_card2card_renewal")(call, state))
            assert [e.kind for e in log.events] == ["callback_answer", "message_answer"]
            assert "FAKE-CARD-P9" in log.events[1].text and "`2000`" in log.events[1].text

        elif control_case == "pay_card_auto":
            oid = _make_pending_renewal(s.db, "custom", s.leg_cc_id, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, "pay_card_auto", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_pay_card_auto_renewal")(call, state))
            inv = s.db.get_pending_card_to_card_invoice_for_ref("order", oid)
            assert inv is not None and inv["base_amount_toman"] == 2000

        elif control_case in ("pay_crypto", "pay_abangateway", "pay_blupal", "pay_noapay"):
            entry = control_case.removeprefix("pay_")
            oid = _make_pending_renewal(s.db, "custom", s.leg_cc_id, "full")
            _seed_gateway_invoice_row(s.db, entry, oid)
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, f"pay_{entry}", msg)
            asyncio.run(find_handler(router, "callback_query", f"cb_pay_{entry}_renewal")(call, state))
            assert len(spies.invoices) == 1 and spies.invoices[0][0] == entry

        elif control_case == "pay_customgw_prompt_and_resume":
            oid = _make_pending_renewal(s.db, "custom", s.leg_cc_id, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, f"pay_customgw:{s.gid_phone}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_pay_customgw_renewal")(call, state))
            assert _state_snapshot(state)[0] == handlers_user.RenewalFlow.waiting_customgw_phone.state
            assert spies.invoices == []
            msg2 = FakeMessage(log, BUYER, from_user=user)
            msg2.contact = SimpleNamespace(user_id=BUYER, phone_number="+15550008888")
            asyncio.run(find_handler(router, "message", "receive_customgw_phone_renewal")(msg2, state))
            assert len(spies.invoices) == 1 and spies.invoices[0][0] == "customgw"
            assert _state_snapshot(state)[0] == handlers_user.RenewalFlow.waiting_receipt.state

        elif control_case == "receive_receipt_photo":
            oid = _make_pending_renewal(s.db, "custom", s.leg_cc_id, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            bot = RecordingBot(log)
            msg_p = FakeMessage(log, BUYER, from_user=user, photo=[FakeFile("s"), FakeFile("leg-photo-p9")])
            asyncio.run(find_handler(router, "message", "receive_renewal_receipt")(msg_p, state, bot))
            row = s.db.get_order(oid)
            assert row["receipt_file_id"] == "leg-photo-p9" and row["admin_chat_id"] == OWNER
            assert _state_snapshot(state) == (None, {})
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "collision_kind,caller",
    [
        # Legacy source='test' colliding with composite custom_config_products & products at same numeric ID
        ("test_vs_comp_ccp", "renew_start_full"),
        ("test_vs_comp_ccp", "renew_start_volume"),
        ("test_vs_comp_ccp", "receive_amount"),
        ("test_vs_comp_ccp", "pay_card_auto"),
        ("test_vs_comp_ccp", "receive_receipt"),
        # Legacy source='custom_config' colliding with composite test_config_plans & products at same numeric ID
        ("custom_vs_comp_testplan", "renew_start_full"),
        ("custom_vs_comp_testplan", "renew_pick"),
        ("custom_vs_comp_testplan", "pay_crypto"),
        ("custom_vs_comp_testplan", "receive_receipt"),
        # Legacy custom origin order (is_custom_config=1, custom_product_id=N legacy) colliding with composite products.id=N
        ("custom_order_vs_comp_product", "pay_blupal"),
    ],
)
def test_renewal_flow_bidirectional_numeric_id_collisions(tmp_path, monkeypatch, _db_templates, collision_kind, caller):
    """Bidirectional numeric ID collisions across tables MUST NOT trigger false-positive composite refusals."""
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, add_ccp_kind=True)
    try:
        db = s.db
        if collision_kind == "test_vs_comp_ccp":
            # Ensure numeric ID N is legacy in test_config_plans AND composite in custom_config_products & products
            target_id = max(s.leg_tp_id, s.comp_ccp_id, s.comp_bank_pid) + 5
            with db._get_conn() as conn:
                conn.execute(
                    "INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) "
                    "VALUES (?, 'Col Leg TP', 'clt', ?, 512, 24, 1, 99, 'legacy')",
                    (target_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, service_kind) "
                    "VALUES (?, 'Col Comp CCP', ?, 5, 100, 'composite')",
                    (target_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO products (id, category_id, name, price, service_kind) VALUES (?, ?, 'Col Comp Prod', 5000, 'composite')",
                    (target_id, s.cat),
                )
            ccid = db.add_custom_config(
                BUYER, s.sid, "col_leg_test_p9", 1, 1, "https://sub.example.invalid/col-test",
                source="test", product_id=target_id,
            )
        elif collision_kind == "custom_vs_comp_testplan":
            target_id = max(s.leg_ccp_id, s.comp_tp_active, s.comp_bank_pid) + 7
            with db._get_conn() as conn:
                conn.execute(
                    "INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, service_kind) "
                    "VALUES (?, 'Col Leg CCP', ?, 5, 100, 'legacy')",
                    (target_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) "
                    "VALUES (?, 'Col Comp TP', 'cct', ?, 512, 24, 1, 99, 'composite')",
                    (target_id, s.sid),
                )
                conn.execute(
                    "INSERT INTO products (id, category_id, name, price, service_kind) VALUES (?, ?, 'Col Comp Prod2', 5000, 'composite')",
                    (target_id, s.cat),
                )
            ccid = db.add_custom_config(
                BUYER, s.sid, "col_leg_custom_p9", 10, 30, "https://sub.example.invalid/col-custom",
                source="custom_config", product_id=target_id,
            )
        else:
            # Custom origin order with is_custom_config=1, legacy custom_product_id, colliding product_id = comp_bank_pid
            oid = db.create_custom_config_order(
                BUYER, 10, "col_ord_p9", s.sid, 5000, custom_product_id=s.leg_ccp_id, custom_duration_days=30
            )
            assert db.approve_custom_config_order(oid)
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET product_id=? WHERE id=?", (s.comp_bank_pid, oid))
            ccid = db.add_custom_config(
                BUYER, s.sid, "col_ord_p9", 10, 30, "https://sub.example.invalid/col-ord",
                order_id=oid, source="custom_config", product_id=s.leg_ccp_id,
            )

        state = make_state(BUYER)
        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user, text="2")

        if caller in ("renew_start_full", "renew_start_volume"):
            rm = "full" if caller == "renew_start_full" else "volume"
            call = FakeCallbackQuery(log, user, f"svc_renew:{rm}:x{ccid}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_start")(call, state))
            if collision_kind == "test_vs_comp_ccp":
                assert len(log.events) == 1 and log.events[0].show_alert
                assert log.events[0].text == "این قابلیت برای کانفیگ تست در دسترس نیست."
            else:
                assert f"svc_renew_pick:full:x{ccid}:{s.leg_auto_pid}" in _flat_callbacks(log.events)

        elif caller == "receive_amount":
            _set_wallet(db, BUYER, 500)
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_amount))
            asyncio.run(
                state.set_data(
                    {
                        "renew_mode": "volume",
                        "renew_cb_id": f"x{ccid}",
                        "renew_target_kind": "custom",
                        "renew_target_id": ccid,
                        "renew_rate": 1000,
                    }
                )
            )
            asyncio.run(find_handler(router, "message", "receive_renewal_amount")(msg, state))
            assert any(o["is_renewal"] for o in db.get_user_orders(BUYER))

        elif caller == "renew_pick":
            _set_wallet(db, BUYER, 1000)
            call = FakeCallbackQuery(log, user, f"svc_renew_pick:full:x{ccid}:{s.leg_auto_pid}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_pick")(call, state))
            assert any(o["is_renewal"] for o in db.get_user_orders(BUYER))

        elif caller == "pay_card_auto":
            oid = _make_pending_renewal(db, "custom", ccid, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, "pay_card_auto", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_pay_card_auto_renewal")(call, state))
            assert db.get_pending_card_to_card_invoice_for_ref("order", oid) is not None

        elif caller in ("pay_crypto", "pay_blupal"):
            entry = caller.removeprefix("pay_")
            oid = _make_pending_renewal(db, "custom", ccid, "full")
            _seed_gateway_invoice_row(db, entry, oid)
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, f"pay_{entry}", msg)
            asyncio.run(find_handler(router, "callback_query", f"cb_pay_{entry}_renewal")(call, state))
            assert len(spies.invoices) == 1 and spies.invoices[0][0] == entry

        elif caller == "receive_receipt":
            oid = _make_pending_renewal(db, "custom", ccid, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            bot = RecordingBot(log)
            msg_p = FakeMessage(log, BUYER, from_user=user, photo=[FakeFile("s"), FakeFile("col-photo")])
            asyncio.run(find_handler(router, "message", "receive_renewal_receipt")(msg_p, state, bot))
            assert db.get_order(oid)["receipt_file_id"] == "col-photo"
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "caller,target_mode",
    [
        ("renew_start_full", "origin_order_composite"),
        ("renew_start_time", "bank_cfg_product"),
        ("receive_amount", "origin_order_composite"),
        ("receive_amount", "bank_cfg_product"),
        ("renew_pick", "origin_order_composite"),
    ],
)
def test_renewal_flow_foreign_owner_opaque(tmp_path, monkeypatch, _db_templates, caller, target_mode):
    """Foreign actor targeting BUYER's parent-composite service gets opaque not-found, not composite_unsupported."""
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        tkind, cb_id, tid = _create_target(s, target_mode)
        state = make_state(FOREIGN)
        spies.effects.clear()
        before = dump(s.db)

        log = TelegramLog()
        user = FakeUser(FOREIGN)
        msg = FakeMessage(log, FOREIGN, from_user=user, text="3")

        if caller.startswith("renew_start_"):
            rm = "full" if caller == "renew_start_full" else "time"
            call = FakeCallbackQuery(log, user, f"svc_renew:{rm}:{cb_id}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_start")(call, state))
            assert len(log.events) == 1 and log.events[0].show_alert and "یافت نشد" in log.events[0].text
        elif caller == "receive_amount":
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_amount))
            asyncio.run(
                state.set_data(
                    {
                        "renew_mode": "time",
                        "renew_cb_id": cb_id,
                        "renew_target_kind": tkind,
                        "renew_target_id": tid,
                        "renew_rate": 500,
                    }
                )
            )
            asyncio.run(find_handler(router, "message", "receive_renewal_amount")(msg, state))
            assert len(log.events) == 1 and "یافت نشد" in log.events[0].text
        else:
            call = FakeCallbackQuery(log, user, f"svc_renew_pick:full:{cb_id}:{s.leg_auto_pid}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_pick")(call, state))
            assert len(log.events) == 1 and log.events[0].show_alert and "یافت نشد" in log.events[0].text

        assert spies.effects == []
        assert dump(s.db) == before
    finally:
        s.db.close()


@pytest.mark.parametrize(
    "caller",
    [
        "renew_start_full",
        "receive_amount",
        "renew_pick",
        "pay_card_auto",
        "pay_noapay",
        "receive_receipt",
    ],
)
def test_renewal_flow_premigration_schema(tmp_path, monkeypatch, _db_templates, caller):
    """Unmigrated pre-migration DB (zero service_kind columns) continues to operate cleanly (SC-012)."""
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates, migrated=False)
    try:
        db = s.db
        state = make_state(BUYER)
        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user, text="2")

        if caller == "renew_start_full":
            call = FakeCallbackQuery(log, user, f"svc_renew:full:x{s.leg_cc_id}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_start")(call, state))
            assert f"svc_renew_pick:full:x{s.leg_cc_id}:{s.leg_auto_pid}" in _flat_callbacks(log.events)
        elif caller == "receive_amount":
            _set_wallet(db, BUYER, 500)
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_amount))
            asyncio.run(
                state.set_data(
                    {
                        "renew_mode": "volume",
                        "renew_cb_id": f"x{s.leg_cc_id}",
                        "renew_target_kind": "custom",
                        "renew_target_id": s.leg_cc_id,
                        "renew_rate": 1000,
                    }
                )
            )
            asyncio.run(find_handler(router, "message", "receive_renewal_amount")(msg, state))
            assert any(o["is_renewal"] for o in db.get_user_orders(BUYER))
        elif caller == "renew_pick":
            _set_wallet(db, BUYER, 1000)
            call = FakeCallbackQuery(log, user, f"svc_renew_pick:full:x{s.leg_cc_id}:{s.leg_auto_pid}", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_service_renew_pick")(call, state))
            assert any(o["is_renewal"] for o in db.get_user_orders(BUYER))
        elif caller == "pay_card_auto":
            oid = _make_pending_renewal(db, "custom", s.leg_cc_id, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, "pay_card_auto", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_pay_card_auto_renewal")(call, state))
            assert db.get_pending_card_to_card_invoice_for_ref("order", oid) is not None
        elif caller == "pay_noapay":
            oid = _make_pending_renewal(db, "custom", s.leg_cc_id, "full")
            _seed_gateway_invoice_row(db, "noapay", oid)
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            call = FakeCallbackQuery(log, user, "pay_noapay", msg)
            asyncio.run(find_handler(router, "callback_query", "cb_pay_noapay_renewal")(call, state))
            assert len(spies.invoices) == 1 and spies.invoices[0][0] == "noapay"
        elif caller == "receive_receipt":
            oid = _make_pending_renewal(db, "custom", s.leg_cc_id, "full")
            asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
            asyncio.run(state.set_data({"order_id": oid}))
            bot = RecordingBot(log)
            msg_p = FakeMessage(log, BUYER, from_user=user, photo=[FakeFile("s"), FakeFile("pre-photo")])
            asyncio.run(find_handler(router, "message", "receive_renewal_receipt")(msg_p, state, bot))
            assert db.get_order(oid)["receipt_file_id"] == "pre-photo"
    finally:
        s.db.close()
