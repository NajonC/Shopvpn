"""T050-CG-P04 (sensitive): Mini App selected GETs and Mini App/admin reverse bank-delete guards."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

import database
from composite import migrations
from tests._harness.legacy_web import load_admin_panel, session_cookie
from tests.characterization.test_unsupported_surfaces import (
    MAIN_TOKEN,
    OWNER,
    _call,
    _load_miniapp,
)
from tests.integration.test_composite_ai_catalog_legacy import dump

USER = 5101
OTHER_USER = 5102


def _table_columns(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _open_main_db(
    tmp_path: Path, *, migrated: bool, add_ccp_service_kind: bool = False
) -> database.Database:
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    if migrated:
        db.close()
        pre_upgrade = tmp_path / "pre_upgrade"
        pre_upgrade.mkdir()
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre_upgrade,
                base_dir=tmp_path,
            ),
            expected_release="001-composite-subscriptions-p4",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_columns(db, "products")
        assert "service_kind" in _table_columns(db, "orders")
        assert "service_kind" not in _table_columns(db, "configs")
        if add_ccp_service_kind:
            with db._get_conn() as conn:
                conn.execute(
                    "ALTER TABLE custom_config_products "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
            assert "service_kind" in _table_columns(db, "custom_config_products")
        else:
            assert "service_kind" not in _table_columns(db, "custom_config_products")
    else:
        assert "service_kind" not in _table_columns(db, "products")
        assert "service_kind" not in _table_columns(db, "orders")
        assert "service_kind" not in _table_columns(db, "configs")
        assert "service_kind" not in _table_columns(db, "custom_config_products")
    db.add_or_update_user(USER, "u5101", "U")
    db.add_or_update_user(OTHER_USER, "u5102", "Other")
    return db


def _mark_composite(db: database.Database, table: str, row_id: int) -> None:
    with db._get_conn() as conn:
        cur = conn.execute(
            f"UPDATE {table} SET service_kind='composite' WHERE id=?",
            (row_id,),
        )
        assert cur.rowcount == 1


def _setup_miniapp(
    tmp_path: Path,
    tmp_path_factory,
    monkeypatch,
    *,
    migrated: bool,
    add_ccp_service_kind: bool = False,
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db = _open_main_db(
        tmp_path, migrated=migrated, add_ccp_service_kind=add_ccp_service_kind
    )
    monkeypatch.setattr(server, "main_db", db)

    auth_calls: list[tuple] = []
    real_upsert = database.Database.add_or_update_user

    def _observe_upsert(self_db, *args, **kwargs):
        res = real_upsert(self_db, *args, **kwargs)
        auth_calls.append((args, kwargs, self_db.db_path))
        return res

    monkeypatch.setattr(database.Database, "add_or_update_user", _observe_upsert)
    return server, db, auth_calls


def _seed_approved_bank_order(
    db: database.Database,
    user_id: int,
    product_id: int,
    link: str,
    *,
    expires_at: str | None = None,
):
    db.add_configs(product_id, [link])
    taken = db.take_unused_configs(product_id, user_id, 1)
    cfg_id = taken[0]["id"]
    oid = db.create_order(user_id, product_id, 50000)
    assert db.approve_order(oid, [cfg_id])
    if expires_at is not None:
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET expires_at=? WHERE id=?", (expires_at, cfg_id))
    return oid, cfg_id


# ---------------------------------------------------------------------------
# P4-1: miniapp/server.py:2959 api_list_public_gateways with explicit product_id
# ---------------------------------------------------------------------------


def _setup_public_gateways(tmp_path, tmp_path_factory, monkeypatch, *, migrated: bool):
    server, db, auth_calls = _setup_miniapp(
        tmp_path, tmp_path_factory, monkeypatch, migrated=migrated
    )
    cat = db.add_category("Gateways Cat")
    leg_pid = db.add_product(cat, "Ordinary Legacy", 50000)
    comp_pid = db.add_product(cat, "SECRET-P4-GW-PROD", 70000)
    if migrated:
        _mark_composite(db, "products", comp_pid)
    db.create_custom_gateway(
        "zarin_custom",
        "Synthetic Custom GW",
        {"type": "synthetic", "url": "https://gw.example.invalid"},
        enabled=True,
        min_amount=0,
    )
    db.set_setting("force_join_enabled", "1")
    db.set_setting("force_join_channel", "@synthetic_chan")

    member_checks: list[tuple] = []

    async def _fake_member(bot_token: str, channel: str, tg_id: int) -> bool:
        member_checks.append((bot_token, channel, tg_id))
        return True

    monkeypatch.setattr(server, "_is_channel_member_http", _fake_member)
    return server, db, auth_calls, member_checks, leg_pid, comp_pid


@pytest.mark.parametrize("with_amount", [False, True], ids=["product_id_only", "product_id_with_amount"])
def test_api_list_public_gateways_explicit_product_id_composite_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, with_amount
):
    server, db, auth_calls, member_checks, _, comp_pid = _setup_public_gateways(
        tmp_path, tmp_path_factory, monkeypatch, migrated=True
    )
    try:
        auth_calls.clear()
        member_checks.clear()
        before = dump(db)
        params = {"product_id": comp_pid}
        if with_amount:
            params["amount"] = 50000
        with caplog.at_level("WARNING"):
            code, result = _call(
                server, "GET", "/api/gateways", token=MAIN_TOKEN, tg_id=USER, params=params
            )

        assert code != 500, f"unexpected HTTP 500: {result}"
        assert len(auth_calls) == 0, (
            "p4 api_list_public_gateways executed auth upsert before composite refusal"
        )
        assert member_checks == [], (
            "p4 api_list_public_gateways executed force-join membership check before composite refusal"
        )
        assert dump(db) == before, (
            "p4 api_list_public_gateways mutated DB before composite refusal"
        )
        assert code == 403 and "composite" in str(result.get("detail", "")).lower(), (
            f"p4 api_list_public_gateways must refuse composite product_id: {code} {result}"
        )
        assert "SECRET-P4-GW-PROD" not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "plain_directory_with_composite_in_catalog",
        "ordinary_legacy_product_id",
        "custom_config_flag_without_product_id",
        "premigration_explicit_product_id",
        "invalid_signature_no_disclosure",
    ],
)
def test_api_list_public_gateways_controls_and_nondisclosure(
    tmp_path, tmp_path_factory, monkeypatch, control
):
    migrated = control != "premigration_explicit_product_id"
    server, db, auth_calls, member_checks, leg_pid, comp_pid = _setup_public_gateways(
        tmp_path, tmp_path_factory, monkeypatch, migrated=migrated
    )
    try:
        auth_calls.clear()
        member_checks.clear()
        before = dump(db)

        if control == "invalid_signature_no_disclosure":
            code, result = _call(
                server,
                "GET",
                "/api/gateways",
                init_data="synthetic-invalid-signature",
                params={"product_id": comp_pid},
            )
            assert code == 401 and result == {"detail": "initData نامعتبر است."}
            assert auth_calls == [] and member_checks == []
            assert dump(db) == before
            return

        params = {}
        if control in ("ordinary_legacy_product_id", "premigration_explicit_product_id"):
            params = {"product_id": leg_pid}
        elif control == "custom_config_flag_without_product_id":
            params = {"custom_config": "true", "amount": 50000}

        code, result = _call(
            server, "GET", "/api/gateways", token=MAIN_TOKEN, tg_id=USER, params=params
        )
        assert code == 200, f"p4 permitted api_list_public_gateways failed: {code} {result}"
        assert len(auth_calls) == 1 and auth_calls[0][0][0] == USER
        assert member_checks == [(MAIN_TOKEN, "@synthetic_chan", USER)]
        assert result == [{"key": "zarin_custom", "name": "Synthetic Custom GW"}]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P4-2: miniapp/server.py:506 api_orders (pending custom_product_id & omitted renewal)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["pending_custom_only", "mixed_pending_custom_and_legacy_bank"])
def test_api_orders_pending_custom_product_composite_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, mode
):
    server, db, auth_calls = _setup_miniapp(
        tmp_path,
        tmp_path_factory,
        monkeypatch,
        migrated=True,
        add_ccp_service_kind=True,
    )
    try:
        sid = db.add_panel_server(
            "Panel", "3xui", "https://panel.example.invalid", "u", "p"
        )
        cat = db.add_category("Orders Cat")
        leg_pid = db.add_product(cat, "Legacy Bank", 50000)
        comp_cp = db.create_custom_config_product("SECRET-P4-CCP", sid, flat_price_per_gb=1000)
        _mark_composite(db, "custom_config_products", comp_cp)

        if mode == "mixed_pending_custom_and_legacy_bank":
            _seed_approved_bank_order(
                db, USER, leg_pid, "https://sub.example.invalid/legacy-bank"
            )

        coid = db.create_custom_config_order(
            USER,
            10,
            "SECRET-P4-CUSER",
            sid,
            20000,
            custom_product_id=comp_cp,
            custom_duration_days=30,
        )
        order_row = db.get_order(coid)
        assert order_row["service_kind"] == "legacy"
        assert order_row["is_custom_config"] == 1
        assert order_row["custom_product_id"] == comp_cp

        auth_calls.clear()
        before = dump(db)
        with caplog.at_level("WARNING"):
            code, result = _call(
                server, "GET", "/api/orders", token=MAIN_TOKEN, tg_id=USER
            )

        assert code != 500, f"unexpected HTTP 500: {result}"
        assert len(auth_calls) == 0, (
            "p4 api_orders pending custom_product_id executed auth upsert before composite refusal"
        )
        assert dump(db) == before, (
            "p4 api_orders pending custom_product_id mutated DB before composite refusal"
        )
        assert code == 403 and "composite" in str(result.get("detail", "")).lower(), (
            f"p4 api_orders must refuse pending custom order with composite custom_product_id: {code} {result}"
        )
        combined = str(result) + caplog.text
        assert "SECRET-P4-CUSER" not in combined and "SECRET-P4-CCP" not in combined
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "omitted_composite_renewal_allows_ordinary_listing",
        "omitted_composite_renewal_product_allows_ordinary_listing",
        "pending_custom_order_numeric_product_collision_legacy",
        "premigration_pending_custom_order",
    ],
)
def test_api_orders_omitted_renewal_and_custom_product_controls(
    tmp_path, tmp_path_factory, monkeypatch, control
):
    migrated = control != "premigration_pending_custom_order"
    add_ccp = control == "pending_custom_order_numeric_product_collision_legacy"
    server, db, auth_calls = _setup_miniapp(
        tmp_path,
        tmp_path_factory,
        monkeypatch,
        migrated=migrated,
        add_ccp_service_kind=add_ccp,
    )
    try:
        sid = db.add_panel_server(
            "Panel", "3xui", "https://panel.example.invalid", "u", "p"
        )
        cat = db.add_category("Orders Cat")
        if control in (
            "omitted_composite_renewal_allows_ordinary_listing",
            "omitted_composite_renewal_product_allows_ordinary_listing",
        ):
            leg_pid = db.add_product(cat, "Legacy Bank", 50000)
            comp_pid = db.add_product(cat, "Composite Product", 80000)
            _mark_composite(db, "products", comp_pid)
            leg_oid, leg_cfg = _seed_approved_bank_order(
                db, USER, leg_pid, "https://sub.example.invalid/legacy-bank-ok"
            )
            ren_oid = db.create_renewal_order(
                USER, "pool", leg_cfg, "full", 10, 30, 50000
            )
            if control == "omitted_composite_renewal_allows_ordinary_listing":
                _mark_composite(db, "orders", ren_oid)
            else:
                with db._get_conn() as conn:
                    conn.execute(
                        "UPDATE orders SET product_id=? WHERE id=?",
                        (comp_pid, ren_oid),
                    )
            expected_id = leg_oid
        elif control == "pending_custom_order_numeric_product_collision_legacy":
            # products.id == 1 is composite; custom_config_products.id == 1 is legacy.
            comp_pid = db.add_product(cat, "Composite Ordinary", 90000)
            _mark_composite(db, "products", comp_pid)
            leg_cp = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=1000)
            assert leg_cp == comp_pid == 1
            expected_id = db.create_custom_config_order(
                USER, 10, "legacy_custom_user", sid, 20000, custom_product_id=leg_cp
            )
        else:
            leg_cp = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=1000)
            expected_id = db.create_custom_config_order(
                USER, 10, "premig_custom_user", sid, 20000, custom_product_id=leg_cp
            )

        auth_calls.clear()
        code, result = _call(
            server, "GET", "/api/orders", token=MAIN_TOKEN, tg_id=USER
        )
        assert code == 200, f"p4 permitted api_orders failed ({control}): {code} {result}"
        assert len(auth_calls) == 1 and auth_calls[0][0][0] == USER
        assert [row["id"] for row in result] == [expected_id]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P4-3: miniapp/server.py:1356 api_expiring bank row resolution
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    [
        "bank_product_forward_link_ordinary_order",
        "bank_product_reverse_link_ordinary_order",
        "bank_row_direct_marker_ordinary_parents",
    ],
)
def test_api_expiring_bank_row_resolution_composite_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, mode
):
    server, db, auth_calls = _setup_miniapp(
        tmp_path, tmp_path_factory, monkeypatch, migrated=True
    )
    fetched: list[str] = []

    async def _fake_fetch(link: str):
        fetched.append(link)
        return {"ok": False, "marker": link}

    monkeypatch.setattr(server, "fetch_sub_info", _fake_fetch)
    try:
        cat = db.add_category("Expiring Cat")
        leg_pid = db.add_product(cat, "Ordinary Parent", 50000)
        comp_pid = db.add_product(cat, "SECRET-P4-EXP-PROD", 90000)
        exp_soon = (
            datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)
        ).isoformat()
        exp_link = "https://sub.example.invalid/SECRET-P4-EXP-LINK"

        bank_pid = leg_pid if mode == "bank_row_direct_marker_ordinary_parents" else comp_pid
        db.add_configs(bank_pid, [exp_link])
        cfg_id = db.take_unused_configs(bank_pid, USER, 1)[0]["id"]
        oid = db.create_order(USER, leg_pid, 50000)
        with db._get_conn() as conn:
            if mode == "bank_product_reverse_link_ordinary_order":
                conn.execute(
                    "UPDATE orders SET status='approved', config_id=? WHERE id=?",
                    (cfg_id, oid),
                )
                conn.execute(
                    "UPDATE configs SET order_id=NULL, expires_at=? WHERE id=?",
                    (exp_soon, cfg_id),
                )
            else:
                conn.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,))
                conn.execute(
                    "UPDATE configs SET order_id=?, expires_at=? WHERE id=?",
                    (oid, exp_soon, cfg_id),
                )

        # Verify real unpatched get_expiring_configs_for_user returns this bank row with legacy o.product_id.
        pre_rows = db.get_expiring_configs_for_user(USER)
        assert any(
            r["config_id"] == cfg_id and r["product_id"] == leg_pid and r["link"] == exp_link
            for r in pre_rows
        )
        assert db.get_order(oid)["service_kind"] == "legacy"
        assert db.get_product(leg_pid)["service_kind"] == "legacy"

        if mode == "bank_row_direct_marker_ordinary_parents":
            orig_get_cfg = db.get_config_by_id

            def _marked_cfg(cid):
                row = orig_get_cfg(cid)
                if row is not None and row["id"] == cfg_id:
                    return {**dict(row), "service_kind": "composite"}
                return row

            monkeypatch.setattr(db, "get_config_by_id", _marked_cfg)
        else:
            _mark_composite(db, "products", comp_pid)

        auth_calls.clear()
        fetched.clear()
        before = dump(db)
        with caplog.at_level("WARNING"):
            code, result = _call(
                server, "GET", "/api/expiring", token=MAIN_TOKEN, tg_id=USER
            )

        assert code != 500, f"unexpected HTTP 500: {result}"
        assert len(auth_calls) == 0, (
            "p4 api_expiring bank row executed auth upsert before composite refusal"
        )
        assert fetched == [], (
            "p4 api_expiring bank row called fetch_sub_info before composite refusal"
        )
        assert dump(db) == before, (
            "p4 api_expiring bank row mutated DB before composite refusal"
        )
        assert code == 403 and "composite" in str(result.get("detail", "")).lower(), (
            f"p4 api_expiring must refuse composite bank row: {code} {result}"
        )
        combined = str(result) + caplog.text
        assert "SECRET-P4-EXP-LINK" not in combined and "SECRET-P4-EXP-PROD" not in combined
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "legacy_due_bank_with_far_and_foreign_composite_bank",
        "legacy_due_custom_numeric_id_collision_with_composite_bank",
        "premigration_due_bank",
    ],
)
def test_api_expiring_bank_controls(
    tmp_path, tmp_path_factory, monkeypatch, control
):
    migrated = control != "premigration_due_bank"
    server, db, auth_calls = _setup_miniapp(
        tmp_path, tmp_path_factory, monkeypatch, migrated=migrated
    )
    fetched: list[str] = []

    async def _fake_fetch(link: str):
        fetched.append(link)
        return {"ok": False, "marker": link}

    monkeypatch.setattr(server, "fetch_sub_info", _fake_fetch)
    try:
        cat = db.add_category("Expiring Ctrl Cat")
        leg_pid = db.add_product(cat, "Ordinary Due", 50000)
        exp_soon = (
            datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)
        ).isoformat()
        exp_far = (
            datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=40)
        ).isoformat()

        if control == "legacy_due_custom_numeric_id_collision_with_composite_bank":
            comp_pid = db.add_product(cat, "Composite Bank", 90000)
            _mark_composite(db, "products", comp_pid)
            _, bank_cid = _seed_approved_bank_order(
                db, USER, comp_pid, "https://sub.example.invalid/far-comp", expires_at=exp_far
            )
            sid = db.add_panel_server(
                "Panel", "3xui", "https://panel.example.invalid", "u", "p"
            )
            expected_link = "https://sub.example.invalid/due-custom-legacy"
            cc_id = db.add_custom_config(
                USER, sid, "legacy_due_cc", 10, 30, expected_link, expires_at=exp_soon
            )
            assert bank_cid == cc_id == 1
        else:
            expected_link = "https://sub.example.invalid/due-bank-legacy"
            _seed_approved_bank_order(db, USER, leg_pid, expected_link, expires_at=exp_soon)
            if migrated:
                comp_pid = db.add_product(cat, "Composite Bank", 90000)
                _mark_composite(db, "products", comp_pid)
                _seed_approved_bank_order(
                    db, USER, comp_pid, "https://sub.example.invalid/far-comp", expires_at=exp_far
                )
                _seed_approved_bank_order(
                    db,
                    OTHER_USER,
                    comp_pid,
                    "https://sub.example.invalid/foreign-due-comp",
                    expires_at=exp_soon,
                )

        auth_calls.clear()
        fetched.clear()
        code, result = _call(
            server, "GET", "/api/expiring", token=MAIN_TOKEN, tg_id=USER
        )
        assert code == 200, f"p4 permitted api_expiring failed ({control}): {code} {result}"
        assert len(auth_calls) == 1 and auth_calls[0][0][0] == USER
        assert fetched == [expected_link]
        assert len(result) == 1 and result[0]["link"] == expected_link
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P4-4: miniapp/server.py:565 api_delete_order_config (reverse orders.config_id & bank product)
# ---------------------------------------------------------------------------


def _seed_null_order_id_bank_row(
    db: database.Database,
    user_id: int,
    bank_product_id: int,
    link: str,
    *,
    reverse_order_product_id: int | None = None,
    mark_reverse_order_composite: bool = False,
):
    db.add_configs(bank_product_id, [link])
    cfg_id = db.take_unused_configs(bank_product_id, user_id, 1)[0]["id"]
    with db._get_conn() as conn:
        conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (cfg_id,))
    oid = None
    if reverse_order_product_id is not None:
        oid = db.create_order(user_id, reverse_order_product_id, 50000)
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE orders SET status='approved', config_id=? WHERE id=?",
                (cfg_id, oid),
            )
        if mark_reverse_order_composite:
            _mark_composite(db, "orders", oid)
    assert db.get_config_by_id(cfg_id)["order_id"] is None
    return cfg_id, oid


@pytest.mark.parametrize(
    "scenario",
    [
        "null_order_id_bank_product_marked",
        "null_order_id_reverse_order_marked",
        "null_order_id_reverse_order_product_marked",
    ],
)
def test_miniapp_bank_delete_reverse_order_and_bank_product_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, scenario
):
    server, db, auth_calls = _setup_miniapp(
        tmp_path, tmp_path_factory, monkeypatch, migrated=True
    )
    del_calls: list[tuple] = []
    real_delete = db.delete_owned_config

    def _observe_delete(*args, **kwargs):
        del_calls.append((args, kwargs))
        return real_delete(*args, **kwargs)

    monkeypatch.setattr(db, "delete_owned_config", _observe_delete)
    try:
        cat = db.add_category("Bank Delete Cat")
        leg_pid = db.add_product(cat, "Legacy Bank", 50000)
        comp_pid = db.add_product(cat, "SECRET-P4-DEL-PROD", 90000)
        _mark_composite(db, "products", comp_pid)

        if scenario == "null_order_id_bank_product_marked":
            cfg_id, _ = _seed_null_order_id_bank_row(
                db, USER, comp_pid, "vless://synthetic@bank-prod.invalid"
            )
        elif scenario == "null_order_id_reverse_order_marked":
            cfg_id, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@rev-order.invalid",
                reverse_order_product_id=leg_pid,
                mark_reverse_order_composite=True,
            )
        else:
            cfg_id, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@rev-prod.invalid",
                reverse_order_product_id=comp_pid,
                mark_reverse_order_composite=False,
            )

        auth_calls.clear()
        del_calls.clear()
        before = dump(db)
        with caplog.at_level("WARNING"):
            code, result = _call(
                server,
                "DELETE",
                f"/api/orders/configs/{cfg_id}",
                token=MAIN_TOKEN,
                tg_id=USER,
            )

        assert code != 500, f"unexpected HTTP 500: {result}"
        assert len(auth_calls) == 0, (
            "p4 api_delete_order_config executed auth upsert before composite refusal"
        )
        assert del_calls == [], (
            "p4 api_delete_order_config called delete_owned_config before composite refusal"
        )
        assert dump(db) == before, (
            "p4 api_delete_order_config mutated DB before composite refusal"
        )
        assert db.get_config_by_id(cfg_id) is not None
        assert code == 403 and result == {"detail": "composite_unsupported"}, (
            f"p4 api_delete_order_config must refuse composite reverse/product bank row: {code} {result}"
        )
        assert "SECRET-P4-DEL-PROD" not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "legacy_null_order_id_reverse_with_composite_sibling",
        "premigration_null_order_id_reverse",
        "invalid_sig_reverse_composite_no_disclosure",
        "foreign_owner_reverse_composite_no_disclosure",
    ],
)
def test_miniapp_bank_delete_reverse_controls_and_nondisclosure(
    tmp_path, tmp_path_factory, monkeypatch, control
):
    migrated = control != "premigration_null_order_id_reverse"
    server, db, auth_calls = _setup_miniapp(
        tmp_path, tmp_path_factory, monkeypatch, migrated=migrated
    )
    del_calls: list[tuple] = []
    real_delete = db.delete_owned_config

    def _observe_delete(*args, **kwargs):
        del_calls.append((args, kwargs))
        return real_delete(*args, **kwargs)

    monkeypatch.setattr(db, "delete_owned_config", _observe_delete)
    try:
        cat = db.add_category("Bank Delete Ctrl Cat")
        leg_pid = db.add_product(cat, "Legacy Bank", 50000)

        if control in (
            "invalid_sig_reverse_composite_no_disclosure",
            "foreign_owner_reverse_composite_no_disclosure",
        ):
            cfg_id, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@rev-nondisclose.invalid",
                reverse_order_product_id=leg_pid,
                mark_reverse_order_composite=True,
            )
            auth_calls.clear()
            del_calls.clear()
            before = dump(db)
            if control == "invalid_sig_reverse_composite_no_disclosure":
                code, result = _call(
                    server,
                    "DELETE",
                    f"/api/orders/configs/{cfg_id}",
                    init_data="synthetic-invalid-signature",
                )
                assert code == 401 and result == {"detail": "initData نامعتبر است."}
                assert auth_calls == [] and del_calls == [] and dump(db) == before
            else:
                code, result = _call(
                    server,
                    "DELETE",
                    f"/api/orders/configs/{cfg_id}",
                    token=MAIN_TOKEN,
                    tg_id=OTHER_USER,
                )
                assert code == 404 and result == {
                    "detail": "کانفیگ یافت نشد یا متعلق به شما نیست."
                }
                assert db.get_config_by_id(cfg_id) is not None
            return

        cfg_id, _ = _seed_null_order_id_bank_row(
            db,
            USER,
            leg_pid,
            "vless://synthetic@rev-legacy.invalid",
            reverse_order_product_id=leg_pid,
            mark_reverse_order_composite=False,
        )
        other_cfg = None
        if migrated:
            other_cfg, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@rev-comp-sibling.invalid",
                reverse_order_product_id=leg_pid,
                mark_reverse_order_composite=True,
            )

        auth_calls.clear()
        del_calls.clear()
        code, result = _call(
            server,
            "DELETE",
            f"/api/orders/configs/{cfg_id}",
            token=MAIN_TOKEN,
            tg_id=USER,
        )
        assert code == 200 and result == {"status": "ok"}, (
            f"p4 permitted api_delete_order_config failed ({control}): {code} {result}"
        )
        assert len(auth_calls) == 1 and auth_calls[0][0][0] == USER
        assert del_calls == [((cfg_id, USER), {})]
        assert db.get_config_by_id(cfg_id) is None
        if other_cfg is not None:
            assert db.get_config_by_id(other_cfg) is not None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P4-5: admin_panel/server.py:2632 api_user_config_delete (reverse orders.config_id & bank product)
# ---------------------------------------------------------------------------


def _setup_admin_bank(tmp_path: Path, monkeypatch, *, migrated: bool):
    db = _open_main_db(tmp_path, migrated=migrated)
    assert db.create_web_admin("owner", "synthetic-hash", role="owner") == 1
    web = load_admin_panel(tmp_path)
    monkeypatch.setattr(web.MAIN_TENANT, "db", db)
    effects: list[tuple] = []
    for name in ("admin_delete_bank_config", "log_admin_action"):
        orig = getattr(db, name)

        def _obs(*args, _name=name, _orig=orig, **kwargs):
            effects.append((_name, *args))
            return _orig(*args, **kwargs)

        monkeypatch.setattr(db, name, _obs)
    return web, db, effects


def _admin_delete(web, config_id: int):
    async def _call_web():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
            base_url="http://panel.test",
        ) as client:
            return await client.delete(
                f"/api/user-configs/{config_id}",
                headers={
                    "Cookie": "panel_session="
                    + session_cookie(web.ADMIN_PANEL_SECRET, 1, "owner", "owner")
                },
            )

    return asyncio.run(_call_web())


@pytest.mark.parametrize(
    "scenario",
    [
        "admin_null_order_id_reverse_order_marked",
        "admin_null_order_id_reverse_order_product_marked",
        "admin_null_order_id_bank_product_marked",
    ],
)
def test_admin_user_config_delete_reverse_order_and_bank_product_refused(
    tmp_path, monkeypatch, caplog, scenario
):
    web, db, effects = _setup_admin_bank(tmp_path, monkeypatch, migrated=True)
    try:
        cat = db.add_category("Admin Bank Cat")
        leg_pid = db.add_product(cat, "Legacy Bank", 50000)
        comp_pid = db.add_product(cat, "SECRET-P4-ADM-PROD", 90000)
        _mark_composite(db, "products", comp_pid)

        if scenario == "admin_null_order_id_bank_product_marked":
            cfg_id, _ = _seed_null_order_id_bank_row(
                db, USER, comp_pid, "vless://synthetic@adm-bank-prod.invalid"
            )
        elif scenario == "admin_null_order_id_reverse_order_marked":
            cfg_id, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@adm-rev-order.invalid",
                reverse_order_product_id=leg_pid,
                mark_reverse_order_composite=True,
            )
        else:
            cfg_id, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@adm-rev-prod.invalid",
                reverse_order_product_id=comp_pid,
                mark_reverse_order_composite=False,
            )

        effects.clear()
        before = dump(db)
        with caplog.at_level("WARNING"):
            resp = _admin_delete(web, cfg_id)

        assert resp.status_code != 500, f"unexpected HTTP 500: {resp.text}"
        assert effects == [], (
            "p4 api_user_config_delete reached admin_delete_bank_config/log_admin_action before composite refusal"
        )
        assert dump(db) == before, (
            "p4 api_user_config_delete mutated DB before composite refusal"
        )
        assert db.get_config_by_id(cfg_id) is not None
        assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
            f"p4 api_user_config_delete must refuse composite reverse/product bank row: {resp.status_code} {resp.text}"
        )
        assert "SECRET-P4-ADM-PROD" not in resp.text + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "admin_legacy_reverse_order_with_composite_sibling_and_custom_collision",
        "admin_premigration_reverse_order",
        "admin_missing_config_404_with_composite_orders",
    ],
)
def test_admin_user_config_delete_reverse_controls(tmp_path, monkeypatch, control):
    migrated = control != "admin_premigration_reverse_order"
    web, db, effects = _setup_admin_bank(tmp_path, monkeypatch, migrated=migrated)
    try:
        cat = db.add_category("Admin Bank Ctrl Cat")
        leg_pid = db.add_product(cat, "Legacy Bank", 50000)

        if control == "admin_missing_config_404_with_composite_orders":
            _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@adm-comp-present.invalid",
                reverse_order_product_id=leg_pid,
                mark_reverse_order_composite=True,
            )
            effects.clear()
            resp = _admin_delete(web, 999999)
            assert resp.status_code == 404
            assert effects == [("admin_delete_bank_config", 999999)]
            return

        cfg_id, _ = _seed_null_order_id_bank_row(
            db,
            USER,
            leg_pid,
            "vless://synthetic@adm-rev-legacy.invalid",
            reverse_order_product_id=leg_pid,
            mark_reverse_order_composite=False,
        )
        other_cfg = None
        cc_id = None
        if migrated:
            other_cfg, _ = _seed_null_order_id_bank_row(
                db,
                USER,
                leg_pid,
                "vless://synthetic@adm-rev-comp-sib.invalid",
                reverse_order_product_id=leg_pid,
                mark_reverse_order_composite=True,
            )
            sid = db.add_panel_server(
                "Panel", "3xui", "https://panel.example.invalid", "u", "p"
            )
            comp_oid = db.create_order(USER, leg_pid, 50000)
            _mark_composite(db, "orders", comp_oid)
            cc_id = db.add_custom_config(
                USER,
                sid,
                "colliding_cc",
                10,
                30,
                "https://sub.example.invalid/cc-collision",
                order_id=comp_oid,
            )
            assert cc_id == cfg_id == 1

        effects.clear()
        resp = _admin_delete(web, cfg_id)
        assert resp.status_code == 200 and resp.json() == {"status": "ok"}, (
            f"p4 permitted api_user_config_delete failed ({control}): {resp.status_code} {resp.text}"
        )
        assert effects[0] == ("admin_delete_bank_config", cfg_id)
        assert effects[1][:3] == ("log_admin_action", 1, "config_delete_admin")
        assert db.get_config_by_id(cfg_id) is None
        if other_cfg is not None:
            assert db.get_config_by_id(other_cfg) is not None
        if cc_id is not None:
            assert db.get_custom_config_by_id(cc_id) is not None
    finally:
        db.close()
