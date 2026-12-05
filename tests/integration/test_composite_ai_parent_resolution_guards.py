"""T050-CG-P07: ai_support.py parent-record resolution guard tests (tasks T050 / T053).

Closes Astra findings.tsv:58-71 and Neon Gap 4a across:
- _tool_check_account_status (ai_support.py:575)
- _resolve_service_target (ai_support.py:874)
- _prepare_renewal (ai_support.py:925)
- all 11 service/renewal AI tools (ai_support.py:982-1153):
  calculate_renewal_cost, renew_service_with_wallet, set_service_auto_renew,
  get_service_history, request_service_qr, request_individual_configs,
  request_toggle_service_enabled, request_rename_service,
  request_regenerate_service_access, request_transfer_service,
  request_delete_service

All tests run on real composite.migrations.migrate v1 schemas (where products,
orders, and test_config_plans carry real service_kind and configs / custom_configs
have NO service_kind column), optional custom_config_products.service_kind schemas,
and unmigrated pre-migration schemas (zero service_kind columns), without
monkeypatching DB row readers.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

import ai_support
import database
import panel_providers
import sub_info
from composite import migrations
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 5201
OTHER_USER = 5202
FOREIGN = 5203

CANARY = "SECRET-P7-COMP"
HIST_CANARY = "SECRET-P7-HIST"

STOCK_TOOLS = [
    "calculate_renewal_cost",
    "renew_service_with_wallet",
    "request_service_qr",
    "request_individual_configs",
    "request_delete_service",
]

ALL_SERVICE_TOOLS = [
    "calculate_renewal_cost",
    "renew_service_with_wallet",
    "set_service_auto_renew",
    "get_service_history",
    "request_service_qr",
    "request_individual_configs",
    "request_toggle_service_enabled",
    "request_rename_service",
    "request_regenerate_service_access",
    "request_transfer_service",
    "request_delete_service",
]

SUMMARY = {
    "data_available": True,
    "used_gb": 4.0,
    "total_gb": 10.0,
    "remaining_gb": 6.0,
    "expires_at_jalali": "نامحدود",
}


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
            expected_release="001-composite-subscriptions-p7",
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


def _install_io_fakes(monkeypatch, db: database.Database) -> SimpleNamespace:
    calls: list[tuple] = []
    history_reads: list[int] = []

    async def fake_fetch(link: str):
        calls.append(("fetch", link))
        return {
            "ok": True,
            "upload": 1024**3,
            "download": 3 * 1024**3,
            "total": 10 * 1024**3,
            "expire": None,
        }

    class FakeProvider:
        async def get_user_usage(self, username: str):
            calls.append(("usage", username))
            return {"status": "active"}

    def fake_get_provider(server):
        calls.append(("provider", server["id"]))
        return FakeProvider()

    orig_hist = db.get_custom_config_history

    def spy_hist(cc_id: int):
        history_reads.append(cc_id)
        return orig_hist(cc_id)

    monkeypatch.setattr(ai_support, "fetch_sub_info", fake_fetch)
    monkeypatch.setattr(sub_info, "fetch_sub_info", fake_fetch)
    monkeypatch.setattr(ai_support, "get_provider", fake_get_provider)
    monkeypatch.setattr(panel_providers, "get_provider", fake_get_provider)
    monkeypatch.setattr(db, "get_custom_config_history", spy_hist)
    return SimpleNamespace(calls=calls, history_reads=history_reads)


def _seed_base(db: database.Database) -> SimpleNamespace:
    db.add_or_update_user(BUYER, "buyer5201", "Buyer")
    db.add_or_update_user(OTHER_USER, "other5202", "Other")
    db.add_or_update_user(FOREIGN, "foreign5203", "Foreign")
    db.add_wallet_credit(BUYER, 50000)
    db.add_wallet_credit(OTHER_USER, 50000)
    db.add_wallet_credit(FOREIGN, 77)
    db.set_setting("renewal_price_per_gb", "1000")
    db.set_setting("renewal_price_per_day", "300")

    sid = db.add_panel_server(
        "Panel P7",
        "3xui",
        "https://panel.example.invalid",
        "fake-user",
        "fake-password",
    )
    cat = db.add_category("Catalog P7")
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
        if origin_order_id is not None:
            conn.execute("UPDATE configs SET order_id=? WHERE id=?", (origin_order_id, cid))
    return cid, oid


def _tool_args(tool_name: str, service_id: str, *, renewal_pid: int, mode: str | None = None) -> dict:
    if tool_name in ("calculate_renewal_cost", "renew_service_with_wallet"):
        chosen = mode or ("time" if service_id.startswith("c") else "full")
        if chosen == "full":
            return {"service_id": service_id, "mode": "full", "product_id": str(renewal_pid)}
        return {"service_id": service_id, "mode": chosen, "amount": 5 if chosen == "volume" else 10}
    if tool_name == "set_service_auto_renew":
        return {"service_id": service_id, "enabled": True}
    if tool_name == "get_service_history":
        return {"service_id": service_id}
    if tool_name in ("request_service_qr", "request_individual_configs", "request_regenerate_service_access", "request_delete_service"):
        return {"service_id": service_id}
    if tool_name == "request_toggle_service_enabled":
        return {"service_id": service_id, "enabled": True}
    if tool_name == "request_rename_service":
        return {"service_id": service_id, "new_name": "renamed_ok"}
    if tool_name == "request_transfer_service":
        return {"service_id": service_id, "target_telegram_id": OTHER_USER}
    raise ValueError(f"Unknown tool: {tool_name}")


def _seed_composite_bank(db: database.Database, base: SimpleNamespace, mode: str) -> tuple[int, int]:
    comp_pid = db.add_product(base.cat, f"{CANARY}-bank-prod", 11000)
    _mark_composite(db, "products", comp_pid)
    if mode == "cfg_product":
        return _add_bank_service(
            db,
            user_id=BUYER,
            cfg_pid=comp_pid,
            order_pid=base.leg_bank_pid,
            link=f"https://sub.example.invalid/{CANARY}-bank",
        )
    if mode == "order_product":
        cid, oid = _add_bank_service(
            db,
            user_id=BUYER,
            cfg_pid=base.leg_bank_pid,
            order_pid=comp_pid,
            link=f"https://sub.example.invalid/{CANARY}-bank",
        )
        # Clear configs.order_id so only approved orders.config_id -> orders.product_id links to comp_pid.
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (cid,))
        return cid, oid
    if mode == "cfg_origin_order":
        orig_oid = db.create_order(BUYER, base.leg_bank_pid, 10000)
        _mark_composite(db, "orders", orig_oid)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='rejected' WHERE id=?", (orig_oid,))
        return _add_bank_service(
            db,
            user_id=BUYER,
            cfg_pid=base.leg_bank_pid,
            order_pid=base.leg_bank_pid,
            link=f"https://sub.example.invalid/{CANARY}-bank",
            origin_order_id=orig_oid,
        )
    raise ValueError(f"Unknown bank mode: {mode}")


def _seed_composite_custom(db: database.Database, base: SimpleNamespace, mode: str) -> int:
    if mode == "origin_order_composite":
        oid = db.create_custom_config_order(
            BUYER, 10, "comp_ord_cc", base.sid, 10000, custom_product_id=base.leg_ccp_id, custom_duration_days=30
        )
        assert db.approve_custom_config_order(oid)
        _mark_composite(db, "orders", oid)
        cc_id = db.add_custom_config(
            BUYER,
            base.sid,
            "comp_ord_cc",
            10,
            30,
            f"https://sub.example.invalid/{CANARY}-custom",
            order_id=oid,
            expires_at="2099-01-01T00:00:00",
            source="custom_config",
            product_id=base.leg_ccp_id,
        )
    elif mode == "origin_order_product_composite":
        comp_auto_pid = db.add_product(
            base.cat,
            f"{CANARY}-direct-prod",
            14000,
            is_auto_provision=True,
            auto_provision_volume_gb=25,
            provision_server_id=base.sid,
        )
        _mark_composite(db, "products", comp_auto_pid)
        oid = db.create_order(BUYER, comp_auto_pid, 14000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,))
        cc_id = db.add_custom_config(
            BUYER,
            base.sid,
            "comp_direct_cc",
            25,
            30,
            f"https://sub.example.invalid/{CANARY}-direct",
            order_id=oid,
            expires_at="2099-01-01T00:00:00",
            source="direct_product",
            product_id=None,
        )
    elif mode == "ccp_parent":
        comp_ccp = db.create_custom_config_product(f"{CANARY}-ccp", base.sid, min_gb=5, max_gb=100)
        _mark_composite(db, "custom_config_products", comp_ccp)
        cc_id = db.add_custom_config(
            BUYER,
            base.sid,
            "comp_ccp_cc",
            10,
            30,
            f"https://sub.example.invalid/{CANARY}-ccp",
            order_id=None,
            expires_at="2099-01-01T00:00:00",
            source="custom_config",
            product_id=comp_ccp,
        )
    elif mode == "origin_order_ccp":
        comp_ccp = db.create_custom_config_product(f"{CANARY}-ord-ccp", base.sid, min_gb=5, max_gb=100)
        _mark_composite(db, "custom_config_products", comp_ccp)
        oid = db.create_custom_config_order(
            BUYER, 10, "comp_ord_ccp_cc", base.sid, 10000, custom_product_id=comp_ccp, custom_duration_days=30
        )
        assert db.approve_custom_config_order(oid)
        cc_id = db.add_custom_config(
            BUYER,
            base.sid,
            "comp_ord_ccp_cc",
            10,
            30,
            f"https://sub.example.invalid/{CANARY}-ord-ccp",
            order_id=oid,
            expires_at="2099-01-01T00:00:00",
            source="custom_config",
            product_id=None,
        )
    elif mode in ("test_plan_active", "test_plan_inactive"):
        comp_tp = db.create_test_config_plan(f"{CANARY}-trial", "ctst", base.sid, 512, 24)
        _mark_composite(db, "test_config_plans", comp_tp)
        if mode == "test_plan_inactive":
            db.update_test_config_plan(comp_tp, is_active=0)
        cc_id = db.add_custom_config(
            BUYER,
            base.sid,
            f"comp_{mode}",
            1,
            1,
            f"https://sub.example.invalid/{CANARY}-trial",
            order_id=None,
            expires_at="2099-01-01T00:00:00",
            source="test",
            product_id=comp_tp,
        )
    else:
        raise ValueError(f"Unknown custom mode: {mode}")

    db.add_custom_config_history(cc_id, "audit_note", HIST_CANARY)
    return cc_id


# ---------------------------------------------------------------------------
# Group 1: _tool_check_account_status parent-only composite refusals (13 cases)
# ---------------------------------------------------------------------------

ACCOUNT_COMP_MODES = [
    "bank_cfg_product",
    "bank_order_product",
    "bank_cfg_origin_order",
    "custom_origin_order",
    "custom_origin_order_product",
    "custom_ccp",
    "custom_origin_order_ccp",
    "custom_test_plan_active",
    "custom_test_plan_inactive",
    "pending_ordinary_product",
    "pending_custom_ccp",
    "pending_renewal_full_product",
    "pending_renewal_bank_target",
]


@pytest.mark.parametrize("mode", ACCOUNT_COMP_MODES)
def test_ai_account_status_parent_composite_refused(tmp_path, monkeypatch, caplog, mode):
    need_ccp_kind = mode in ("custom_ccp", "custom_origin_order_ccp", "pending_custom_ccp")
    db = _open_db(tmp_path / mode, migrated=True, add_ccp_kind=need_ccp_kind)
    try:
        base = _seed_base(db)
        if mode == "bank_cfg_product":
            _seed_composite_bank(db, base, "cfg_product")
        elif mode == "bank_order_product":
            _seed_composite_bank(db, base, "order_product")
        elif mode == "bank_cfg_origin_order":
            _seed_composite_bank(db, base, "cfg_origin_order")
        elif mode == "custom_origin_order":
            _seed_composite_custom(db, base, "origin_order_composite")
        elif mode == "custom_origin_order_product":
            _seed_composite_custom(db, base, "origin_order_product_composite")
        elif mode == "custom_ccp":
            _seed_composite_custom(db, base, "ccp_parent")
        elif mode == "custom_origin_order_ccp":
            _seed_composite_custom(db, base, "origin_order_ccp")
        elif mode == "custom_test_plan_active":
            _seed_composite_custom(db, base, "test_plan_active")
        elif mode == "custom_test_plan_inactive":
            _seed_composite_custom(db, base, "test_plan_inactive")
        elif mode == "pending_ordinary_product":
            comp_pid = db.add_product(base.cat, f"{CANARY}-pend-prod", 11000)
            _mark_composite(db, "products", comp_pid)
            db.create_order(BUYER, comp_pid, 11000)
        elif mode == "pending_custom_ccp":
            comp_ccp = db.create_custom_config_product(f"{CANARY}-pend-ccp", base.sid, min_gb=5, max_gb=50)
            _mark_composite(db, "custom_config_products", comp_ccp)
            db.create_custom_config_order(
                BUYER, 10, "pend_comp_cc", base.sid, 10000, custom_product_id=comp_ccp, custom_duration_days=30
            )
        elif mode == "pending_renewal_full_product":
            comp_auto = db.add_product(
                base.cat, f"{CANARY}-pend-ren-prod", 13000, is_auto_provision=True, auto_provision_volume_gb=20
            )
            _mark_composite(db, "products", comp_auto)
            roid = db.create_renewal_order(BUYER, "custom", base.leg_cc_id, "full", 20, 30, 13000)
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET product_id=? WHERE id=?", (comp_auto, roid))
        elif mode == "pending_renewal_bank_target":
            comp_cid, orig_oid = _seed_composite_bank(db, base, "cfg_product")
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET user_deleted=1 WHERE id=?", (orig_oid,))
            db.create_renewal_order(BUYER, "config", comp_cid, "time", 0, 10, 3000)
        else:
            raise ValueError(mode)

        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, BUYER, "check_account_status", {}))

        assert res.get("ok") is False, (mode, res)
        assert "composite" in str(res.get("reason", "")).lower(), (mode, res)
        assert "active_services" not in res
        assert "pending_orders" not in res
        assert fakes.calls == [], (mode, fakes.calls)
        assert CANARY not in str(res) + caplog.text
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 2: _tool_check_account_status controls, collisions, isolation & pre-migration (7 cases)
# ---------------------------------------------------------------------------

ACCOUNT_CONTROL_MODES = [
    "migrated_legacy_full_account",
    "collision_test_vs_comp_ccp_and_product",
    "collision_custom_vs_comp_testplan_and_product",
    "collision_pending_custom_vs_comp_product",
    "rejected_and_hidden_composite_parent_orders",
    "foreign_owner_composite_isolated",
    "premigration_schema",
]


@pytest.mark.parametrize("mode", ACCOUNT_CONTROL_MODES)
def test_ai_account_status_controls_collisions_isolation_premigration(tmp_path, monkeypatch, caplog, mode):
    migrated = mode != "premigration_schema"
    add_ccp = mode in (
        "collision_test_vs_comp_ccp_and_product",
        "collision_custom_vs_comp_testplan_and_product",
        "collision_pending_custom_vs_comp_product",
    )
    db = _open_db(tmp_path / mode, migrated=migrated, add_ccp_kind=add_ccp)
    try:
        base = _seed_base(db)
        pend_oid = db.create_order(BUYER, base.leg_bank_pid, 10000)
        extra_services = []
        extra_calls = []

        if mode == "collision_test_vs_comp_ccp_and_product":
            # Force numeric ID K collision: legacy test_config_plans(id=K) vs composite ccp(id=K) & products(id=K).
            assert base.leg_test_plan_id == 1
            assert base.leg_ccp_id == 1
            assert base.leg_bank_pid == 1
            comp_ccp_same = db.create_custom_config_product(f"{CANARY}-coll-ccp", base.sid)
            comp_prod_same = db.add_product(base.cat, f"{CANARY}-coll-prod", 10000)
            # Align a fresh legacy test plan with an existing composite ccp and composite product ID.
            tp_k = db.create_test_config_plan("Legacy Trial K", "ltk", base.sid, 512, 24)
            assert tp_k == comp_ccp_same
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (?, ?, ?, 9000, 1, 'composite')", (99, base.cat, f"{CANARY}-p99"))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (?, ?, ?, 5, 50, 1, 99, 'composite')", (99, f"{CANARY}-ccp99", base.sid))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (?, 'Legacy Trial 99', 'lt99', ?, 512, 24, 1, 99, 'legacy')", (99, base.sid))
            tcc = db.add_custom_config(
                BUYER, base.sid, "leg_test_99", 1, 1, "https://sub.example.invalid/leg-test-99",
                source="test", product_id=99, expires_at="2099-01-01T00:00:00",
            )
            extra_services.append({
                "service_id": f"x{tcc}", "name": "leg_test_99", "enabled": True,
                "auto_renew": False, **SUMMARY, "panel_status": "فعال",
            })
            extra_calls += [("fetch", "https://sub.example.invalid/leg-test-99"), ("provider", base.sid), ("usage", "leg_test_99")]
        elif mode == "collision_custom_vs_comp_testplan_and_product":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (?, ?, ?, 9000, 1, 'composite')", (88, base.cat, f"{CANARY}-p88"))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (?, ?, 'ct88', ?, 512, 24, 1, 88, 'composite')", (88, f"{CANARY}-tp88", base.sid))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (?, 'Legacy CCP 88', ?, 5, 50, 1, 88, 'legacy')", (88, base.sid))
            ccc = db.add_custom_config(
                BUYER, base.sid, "leg_cust_88", 10, 30, "https://sub.example.invalid/leg-cust-88",
                source="custom_config", product_id=88, expires_at="2099-01-01T00:00:00",
            )
            extra_services.append({
                "service_id": f"x{ccc}", "name": "leg_cust_88", "enabled": True,
                "auto_renew": False, **SUMMARY, "panel_status": "فعال",
            })
            extra_calls += [("fetch", "https://sub.example.invalid/leg-cust-88"), ("provider", base.sid), ("usage", "leg_cust_88")]
        elif mode == "collision_pending_custom_vs_comp_product":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (?, ?, ?, 9000, 1, 'composite')", (77, base.cat, f"{CANARY}-p77"))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (?, 'Legacy CCP 77', ?, 5, 50, 1, 77, 'legacy')", (77, base.sid))
            c_pend = db.create_custom_config_order(BUYER, 10, "pend_leg_77", base.sid, 10000, custom_product_id=77, custom_duration_days=30)
            with db._get_conn() as conn:
                # Even if product_id collides with a composite products row, custom order uses custom_product_id.
                conn.execute("UPDATE orders SET product_id=77 WHERE id=?", (c_pend,))
            extra_pend = [{"order_id": c_pend, "status": "pending"}]
        elif mode == "rejected_and_hidden_composite_parent_orders":
            comp_pid = db.add_product(base.cat, f"{CANARY}-unused-prod", 11000)
            _mark_composite(db, "products", comp_pid)
            rej_oid = db.create_order(BUYER, comp_pid, 11000)
            hid_oid = db.create_order(BUYER, comp_pid, 11000)
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET status='rejected' WHERE id=?", (rej_oid,))
                conn.execute("UPDATE orders SET user_deleted=1 WHERE id=?", (hid_oid,))
        elif mode == "foreign_owner_composite_isolated":
            _seed_composite_bank(db, base, "cfg_product")
            _seed_composite_custom(db, base, "origin_order_composite")
            _seed_composite_custom(db, base, "test_plan_inactive")
            comp_pid = db.add_product(base.cat, f"{CANARY}-for-pend", 11000)
            _mark_composite(db, "products", comp_pid)
            db.create_order(BUYER, comp_pid, 11000)

        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        user = FOREIGN if mode == "foreign_owner_composite_isolated" else BUYER
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, user, "check_account_status", {}))

        if mode == "foreign_owner_composite_isolated":
            assert res == {"wallet_balance_toman": 77, "active_services": [], "pending_orders": []}
            assert fakes.calls == []
            assert CANARY not in caplog.text
        else:
            expected_services = [
                {"order_id": base.leg_bank_oid, "service_id": f"c{base.leg_cid}", **SUMMARY},
                *extra_services,
                {
                    "service_id": f"x{base.leg_cc_id}",
                    "name": "leg_custom_1",
                    "enabled": True,
                    "auto_renew": False,
                    **SUMMARY,
                    "panel_status": "فعال",
                },
            ]
            expected_pending = (extra_pend if mode == "collision_pending_custom_vs_comp_product" else []) + [
                {"order_id": pend_oid, "status": "pending"}
            ]
            assert res == {
                "wallet_balance_toman": 50000,
                "active_services": expected_services,
                "pending_orders": expected_pending,
            }
            assert Counter(fakes.calls) == Counter([
                ("fetch", "https://sub.example.invalid/leg-bank"),
                ("fetch", "https://sub.example.invalid/leg-custom"),
                ("provider", base.sid),
                ("usage", "leg_custom_1"),
                *extra_calls,
            ])
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 3: Stock (c<cid>) AI tools parent-only composite refusals (16 cases)
# ---------------------------------------------------------------------------

STOCK_COMP_CASES = [
    (tool, mode)
    for tool in STOCK_TOOLS
    for mode in ("cfg_product", "order_product", "cfg_origin_order")
] + [("set_service_auto_renew", "cfg_product")]


@pytest.mark.parametrize("tool_name,mode", STOCK_COMP_CASES)
def test_ai_stock_tools_parent_composite_refused(tmp_path, monkeypatch, caplog, tool_name, mode):
    db = _open_db(tmp_path / f"{tool_name}_{mode}", migrated=True)
    try:
        base = _seed_base(db)
        comp_cid, _ = _seed_composite_bank(db, base, mode)
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, f"c{comp_cid}", renewal_pid=base.leg_auto_pid)
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, args))

        assert res.get("ok") is False, (tool_name, mode, res)
        assert "composite" in str(res.get("reason", "")).lower(), (tool_name, mode, res)
        assert CANARY not in str(res) + caplog.text
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 4: Custom (x<ccid>) & renewal AI tools parent-only composite refusals (72 cases)
# ---------------------------------------------------------------------------

CUSTOM_PARENT_MODES = [
    "origin_order_composite",
    "origin_order_product_composite",
    "ccp_parent",
    "origin_order_ccp",
    "test_plan_active",
    "test_plan_inactive",
]


@pytest.mark.parametrize("mode", CUSTOM_PARENT_MODES)
@pytest.mark.parametrize("tool_name", ALL_SERVICE_TOOLS)
def test_ai_custom_tools_parent_composite_refused(tmp_path, monkeypatch, caplog, tool_name, mode):
    need_ccp = mode in ("ccp_parent", "origin_order_ccp")
    db = _open_db(tmp_path / f"{tool_name}_{mode}", migrated=True, add_ccp_kind=need_ccp)
    try:
        base = _seed_base(db)
        comp_cc = _seed_composite_custom(db, base, mode)
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, f"x{comp_cc}", renewal_pid=base.leg_auto_pid)
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, args))

        assert res.get("ok") is False, (tool_name, mode, res)
        assert "composite" in str(res.get("reason", "")).lower(), (tool_name, mode, res)
        assert "events" not in res
        assert "price_toman" not in res
        assert CANARY not in str(res) + caplog.text
        assert HIST_CANARY not in str(res) + caplog.text
        assert fakes.calls == []
        assert fakes.history_reads == []
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("tool_name", ["calculate_renewal_cost", "renew_service_with_wallet"])
@pytest.mark.parametrize("ren_mode", ["volume", "time"])
def test_ai_custom_renewal_volume_and_time_parent_composite_refused(tmp_path, monkeypatch, caplog, tool_name, ren_mode):
    db = _open_db(tmp_path / f"{tool_name}_{ren_mode}", migrated=True)
    try:
        base = _seed_base(db)
        comp_cc = _seed_composite_custom(db, base, "origin_order_composite")
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, f"x{comp_cc}", renewal_pid=base.leg_auto_pid, mode=ren_mode)
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, args))

        assert res.get("ok") is False, (tool_name, ren_mode, res)
        assert "composite" in str(res.get("reason", "")).lower(), (tool_name, ren_mode, res)
        assert "price_toman" not in res
        assert CANARY not in str(res) + caplog.text
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("tool_name", ["calculate_renewal_cost", "renew_service_with_wallet"])
def test_ai_full_renewal_real_migrated_composite_product_refused(tmp_path, monkeypatch, caplog, tool_name):
    db = _open_db(tmp_path / f"full_sku_{tool_name}", migrated=True)
    try:
        base = _seed_base(db)
        comp_auto_pid = db.add_product(
            base.cat,
            f"{CANARY}-full-sku",
            14000,
            is_auto_provision=True,
            auto_provision_volume_gb=30,
            provision_server_id=base.sid,
        )
        _mark_composite(db, "products", comp_auto_pid)
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, f"x{base.leg_cc_id}", renewal_pid=comp_auto_pid, mode="full")
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, args))

        assert res.get("ok") is False, (tool_name, res)
        assert "composite" in str(res.get("reason", "")).lower(), (tool_name, res)
        assert CANARY not in str(res) + caplog.text
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group 5: Service tools controls — sibling legacy, collisions, foreign opaque, pre-migration (59 cases)
# ---------------------------------------------------------------------------

def _expected_custom_ok(db: database.Database, tool_name: str, cc_id: int, renewal_pid: int, mode: str = "full") -> dict:
    sid = f"x{cc_id}"
    if tool_name in ("calculate_renewal_cost", "renew_service_with_wallet"):
        if mode == "full":
            return {
                "ok": True,
                "service_id": sid,
                "mode": "full",
                "amount": None,
                "product_id": str(renewal_pid),
                "price_toman": 12000,
                "summary": "Legacy Full Renewal",
                "wallet_balance_toman": 50000,
                "wallet_covers_full_amount": True,
            }
        price = 5000 if mode == "volume" else 3000
        return {
            "ok": True,
            "service_id": sid,
            "mode": mode,
            "amount": 5 if mode == "volume" else 10,
            "product_id": None,
            "price_toman": price,
            "summary": "5 گیگابایت" if mode == "volume" else "10 روز",
            "wallet_balance_toman": 50000,
            "wallet_covers_full_amount": True,
        }
    if tool_name == "set_service_auto_renew":
        return {"ok": True, "service_id": sid, "enabled": True}
    if tool_name == "get_service_history":
        rows = db.get_custom_config_history(cc_id)
        return {
            "ok": True,
            "events": [{"type": r["event_type"], "detail": r["detail"] or "", "at": r["created_at"]} for r in rows],
        }
    if tool_name in ("request_service_qr", "request_individual_configs", "request_regenerate_service_access", "request_delete_service"):
        return {"ok": True, "service_id": sid}
    if tool_name == "request_toggle_service_enabled":
        return {"ok": True, "service_id": sid, "enabled": True}
    if tool_name == "request_rename_service":
        return {"ok": True, "service_id": sid, "new_name": "renamed_ok"}
    if tool_name == "request_transfer_service":
        return {"ok": True, "service_id": sid, "target_telegram_id": OTHER_USER}
    raise ValueError(tool_name)


@pytest.mark.parametrize("tool_name", STOCK_TOOLS + ["set_service_auto_renew"])
def test_ai_stock_tools_sibling_legacy_exact(tmp_path, monkeypatch, tool_name):
    db = _open_db(tmp_path / f"sib_stock_{tool_name}", migrated=True)
    try:
        base = _seed_base(db)
        _seed_composite_bank(db, base, "cfg_product")
        _seed_composite_custom(db, base, "origin_order_composite")
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        sid = f"c{base.leg_cid}"
        res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, _tool_args(tool_name, sid, renewal_pid=base.leg_auto_pid)))
        if tool_name in ("calculate_renewal_cost", "renew_service_with_wallet"):
            assert res == {
                "ok": True,
                "service_id": sid,
                "mode": "time",
                "amount": 10,
                "product_id": None,
                "price_toman": 3000,
                "summary": "10 روز",
                "wallet_balance_toman": 50000,
                "wallet_covers_full_amount": True,
            }
        elif tool_name == "set_service_auto_renew":
            assert res == {"ok": False, "reason": "not_a_custom_service"}
        else:
            assert res == {"ok": True, "service_id": sid}
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()


CUSTOM_LEGACY_CASES = [
    (t, None) for t in ALL_SERVICE_TOOLS
] + [
    ("calculate_renewal_cost", "volume"),
    ("renew_service_with_wallet", "time"),
]


@pytest.mark.parametrize("tool_name,ren_mode", CUSTOM_LEGACY_CASES)
def test_ai_custom_tools_sibling_legacy_exact(tmp_path, monkeypatch, tool_name, ren_mode):
    db = _open_db(tmp_path / f"sib_cust_{tool_name}_{ren_mode}", migrated=True)
    try:
        base = _seed_base(db)
        _seed_composite_bank(db, base, "cfg_product")
        _seed_composite_custom(db, base, "origin_order_composite")
        _seed_composite_custom(db, base, "test_plan_inactive")
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, f"x{base.leg_cc_id}", renewal_pid=base.leg_auto_pid, mode=ren_mode)
        res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, args))
        expected = _expected_custom_ok(db, tool_name, base.leg_cc_id, base.leg_auto_pid, mode=ren_mode or "full")
        assert res == expected
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("direction", ["test_collides_with_comp_ccp_and_product", "custom_collides_with_comp_testplan_and_product"])
@pytest.mark.parametrize("tool_name", ALL_SERVICE_TOOLS)
def test_ai_service_tools_bidirectional_numeric_id_collisions(tmp_path, monkeypatch, direction, tool_name):
    db = _open_db(tmp_path / f"coll_{direction}_{tool_name}", migrated=True, add_ccp_kind=True)
    try:
        base = _seed_base(db)
        if direction == "test_collides_with_comp_ccp_and_product":
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (99, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p99"))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (99, ?, ?, 5, 50, 1, 99, 'composite')", (f"{CANARY}-ccp99", base.sid))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (99, 'Legacy Trial 99', 'lt99', ?, 512, 24, 1, 99, 'legacy')", (base.sid,))
            cc_id = db.add_custom_config(
                BUYER, base.sid, "leg_test_99", 1, 1, "https://sub.example.invalid/leg-test-99",
                source="test", product_id=99, expires_at="2099-01-01T00:00:00",
            )
        else:
            with db._get_conn() as conn:
                conn.execute("INSERT INTO products (id, category_id, name, price, is_active, service_kind) VALUES (88, ?, ?, 9000, 1, 'composite')", (base.cat, f"{CANARY}-p88"))
                conn.execute("INSERT INTO test_config_plans (id, name, name_prefix, panel_server_id, volume_mb, duration_hours, is_active, sort_order, service_kind) VALUES (88, ?, 'ct88', ?, 512, 24, 1, 88, 'composite')", (f"{CANARY}-tp88", base.sid))
                conn.execute("INSERT INTO custom_config_products (id, name, panel_server_id, min_gb, max_gb, is_active, sort_order, service_kind) VALUES (88, 'Legacy CCP 88', ?, 5, 50, 1, 88, 'legacy')", (base.sid,))
            cc_id = db.add_custom_config(
                BUYER, base.sid, "leg_cust_88", 10, 30, "https://sub.example.invalid/leg-cust-88",
                source="custom_config", product_id=88, expires_at="2099-01-01T00:00:00",
            )

        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, f"x{cc_id}", renewal_pid=base.leg_auto_pid)
        res = asyncio.run(ai_support._run_tool(db, BUYER, tool_name, args))

        if direction == "test_collides_with_comp_ccp_and_product" and tool_name in ("calculate_renewal_cost", "renew_service_with_wallet"):
            assert res == {"ok": False, "reason": "test_service_not_renewable"}
        elif direction == "test_collides_with_comp_ccp_and_product" and tool_name in ("request_regenerate_service_access", "request_transfer_service"):
            assert res == {"ok": False, "reason": "test_service_not_supported"}
        else:
            assert res == _expected_custom_ok(db, tool_name, cc_id, base.leg_auto_pid)
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()


FOREIGN_CASES = [
    ("bank", t) for t in STOCK_TOOLS
] + [
    ("custom", t) for t in ALL_SERVICE_TOOLS
]


@pytest.mark.parametrize("target_kind,tool_name", FOREIGN_CASES)
def test_ai_service_tools_foreign_owner_opaque(tmp_path, monkeypatch, caplog, target_kind, tool_name):
    db = _open_db(tmp_path / f"for_{target_kind}_{tool_name}", migrated=True)
    try:
        base = _seed_base(db)
        if target_kind == "bank":
            comp_cid, _ = _seed_composite_bank(db, base, "cfg_product")
            service_id = f"c{comp_cid}"
        else:
            comp_cc = _seed_composite_custom(db, base, "origin_order_composite")
            service_id = f"x{comp_cc}"
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        args = _tool_args(tool_name, service_id, renewal_pid=base.leg_auto_pid)
        with caplog.at_level("WARNING"):
            res = asyncio.run(ai_support._run_tool(db, FOREIGN, tool_name, args))

        assert res == {"ok": False, "reason": "service_not_found"}
        assert CANARY not in str(res) + caplog.text
        assert HIST_CANARY not in str(res) + caplog.text
        assert fakes.calls == []
        assert fakes.history_reads == []
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("target_kind", ["stock", "custom"])
def test_ai_service_tools_premigration_schema(tmp_path, monkeypatch, target_kind):
    db = _open_db(tmp_path / f"premig_{target_kind}", migrated=False)
    try:
        base = _seed_base(db)
        fakes = _install_io_fakes(monkeypatch, db)
        before = dump(db)
        if target_kind == "stock":
            sid = f"c{base.leg_cid}"
            for tool_name in STOCK_TOOLS:
                res = asyncio.run(
                    ai_support._run_tool(db, BUYER, tool_name, _tool_args(tool_name, sid, renewal_pid=base.leg_auto_pid))
                )
                assert res.get("ok") is True, (tool_name, res)
        else:
            sid = f"x{base.leg_cc_id}"
            for tool_name in ALL_SERVICE_TOOLS:
                res = asyncio.run(
                    ai_support._run_tool(db, BUYER, tool_name, _tool_args(tool_name, sid, renewal_pid=base.leg_auto_pid))
                )
                assert res == _expected_custom_ok(db, tool_name, base.leg_cc_id, base.leg_auto_pid), (tool_name, res)
        assert fakes.calls == []
        assert dump(db) == before
    finally:
        db.close()
