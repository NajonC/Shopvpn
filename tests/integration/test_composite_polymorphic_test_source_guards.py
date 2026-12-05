"""T050-CG-P06 (sensitive): Polymorphic source='test' custom_configs.product_id -> test_config_plans & trial status.

Covers:
1. All 5 source='test'-permitting/handling Mini App routes:
   - miniapp/server.py:578  GET    /api/custom-configs                (api_custom_configs)
   - miniapp/server.py:604  DELETE /api/custom-configs/{id}           (api_delete_custom_config)
   - miniapp/server.py:756  GET    /api/custom-configs/{id}/history   (api_custom_config_history)
   - miniapp/server.py:1319 GET    /api/sub-info                      (api_sub_info)
   - miniapp/server.py:1356 GET    /api/expiring                      (api_expiring — native source!='test' exclusion)
2. Owner web custom-config mutations:
   - admin_panel/server.py:2791 DELETE /api/custom-configs/{id}           (api_admin_custom_config_delete)
   - admin_panel/server.py:2731 POST   /api/custom-configs/{id}/transfer  (api_admin_custom_config_transfer)
3. Trial status with inactive composite test plan:
   - miniapp/server.py:1151 GET /api/test-config (api_test_config_status)

Verifies both composite refusal/exclusion on real v1 migrated schemas (test_config_plans.service_kind)
and non-false-positive on numeric ID collision between test_config_plans and custom_config_products.
"""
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
from tests._harness.legacy_web import drain_tasks, load_admin_panel, session_cookie
from tests.characterization.test_unsupported_surfaces import (
    MAIN_TOKEN,
    OWNER,
    _call,
    _load_miniapp,
)
from tests.integration.test_composite_ai_catalog_legacy import dump

USER = 5101
OTHER_USER = 5102
TARGET_USER = 5202
LEGACY_TEST_ERR = "این قابلیت برای کانفیگ تست در دسترس نیست."


def _table_columns(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _open_main_db(
    tmp_path: Path,
    *,
    migrated: bool,
    add_ccp_service_kind: bool = False,
) -> database.Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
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
            expected_release="001-composite-subscriptions-p6",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_columns(db, "products")
        assert "service_kind" in _table_columns(db, "orders")
        assert "service_kind" in _table_columns(db, "test_config_plans")
        assert "service_kind" not in _table_columns(db, "custom_configs")
        assert "service_kind" not in _table_columns(db, "custom_config_products")
        if add_ccp_service_kind:
            with db._get_conn() as conn:
                conn.execute(
                    "ALTER TABLE custom_config_products "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
            assert "service_kind" in _table_columns(db, "custom_config_products")
    else:
        for tbl in ("products", "orders", "test_config_plans", "custom_configs", "custom_config_products"):
            assert "service_kind" not in _table_columns(db, tbl)
    db.add_or_update_user(USER, "u5101", "Buyer")
    db.add_or_update_user(OTHER_USER, "u5102", "Other")
    db.add_or_update_user(TARGET_USER, "u5202", "Recipient")
    return db


def _mark_composite(db: database.Database, table: str, row_id: int) -> None:
    with db._get_conn() as conn:
        cur = conn.execute(
            f"UPDATE {table} SET service_kind='composite' WHERE id=?",
            (row_id,),
        )
        assert cur.rowcount == 1


def _seed_panel_and_cat(db: database.Database) -> tuple[int, int]:
    sid = db.add_panel_server(
        "SyntheticPanel", "3xui", "https://panel.example.invalid", "fake-user", "fake-pass"
    )
    db.update_panel_server(sid, used_for_custom_config=1, used_for_test_config=1)
    cat = db.add_category("VPN")
    return sid, cat


def _setup_miniapp(server, db: database.Database, monkeypatch):
    monkeypatch.setattr(server, "main_db", db)

    auth_calls: list[tuple] = []
    real_upsert = database.Database.add_or_update_user

    def _observe_upsert(self_db, *args, **kwargs):
        res = real_upsert(self_db, *args, **kwargs)
        auth_calls.append((args, kwargs))
        return res

    monkeypatch.setattr(database.Database, "add_or_update_user", _observe_upsert)

    fetch_calls: list[str] = []

    async def _fake_fetch(link: str):
        fetch_calls.append(link)
        return {"ok": False, "marker": link}

    monkeypatch.setattr(server, "fetch_sub_info", _fake_fetch)

    provider_calls: list[tuple] = []

    class _Provider:
        async def delete_user(self, username: str):
            provider_calls.append(("delete_user", username))

    def _fake_provider(srv):
        provider_calls.append(("factory", srv["id"]))
        return _Provider()

    monkeypatch.setattr(server, "get_provider", _fake_provider)

    history_calls: list[int] = []
    real_hist = db.get_custom_config_history

    def _observe_hist(cc_id: int, *args, **kwargs):
        history_calls.append(cc_id)
        return real_hist(cc_id, *args, **kwargs)

    monkeypatch.setattr(db, "get_custom_config_history", _observe_hist)

    return auth_calls, fetch_calls, provider_calls, history_calls


def _due_iso(days: int = 2) -> str:
    return (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=days)).isoformat()


# ===========================================================================
# 1. Mini App 4 source='test'-permitting routes: composite refusal
# ===========================================================================


@pytest.mark.parametrize(
    "route,variant",
    [
        ("customs", "test_only_active"),
        ("customs", "test_only_inactive"),
        ("customs", "mixed_with_legacy"),
        ("delete", "active_plan"),
        ("delete", "inactive_plan"),
        ("history", "active_plan"),
        ("sub_info", "active_plan"),
        ("sub_info", "inactive_plan"),
    ],
)
def test_miniapp_polymorphic_test_source_composite_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, route, variant
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
    try:
        sid, cat = _seed_panel_and_cat(db)
        canary = f"SECRET-P6-{route.upper()}-{variant.upper()}"
        link = f"https://sub.example.invalid/{canary}"
        # Legacy decoys sharing the same numeric id in custom_config_products & products
        leg_pid = db.add_product(cat, "Legacy Catalog Decoy", 50_000)
        leg_cpid = db.create_custom_config_product("Legacy CCP Decoy", sid, flat_price_per_gb=10_000)
        tpid = db.create_test_config_plan(canary, "ct", sid, 256, 6)
        assert tpid == leg_cpid == leg_pid
        _mark_composite(db, "test_config_plans", tpid)
        if "inactive" in variant:
            db.update_test_config_plan(tpid, is_active=0)

        cc_test = db.add_custom_config(
            USER, sid, "p6_comp_test", 1, 1, link, expires_at=_due_iso(), source="test", product_id=tpid
        )
        if variant == "mixed_with_legacy":
            db.add_custom_config(
                USER, sid, "p6_leg_custom", 10, 30, "https://sub.example.invalid/leg-custom",
                expires_at=_due_iso(20), source="custom_config", product_id=leg_cpid,
            )

        auth_calls, fetch_calls, provider_calls, history_calls = _setup_miniapp(server, db, monkeypatch)
        before = dump(db)

        with caplog.at_level("WARNING"):
            if route == "customs":
                code, result = _call(server, "GET", "/api/custom-configs", token=MAIN_TOKEN, tg_id=USER)
            elif route == "delete":
                code, result = _call(server, "DELETE", f"/api/custom-configs/{cc_test}", token=MAIN_TOKEN, tg_id=USER)
            elif route == "history":
                code, result = _call(
                    server, "GET", f"/api/custom-configs/{cc_test}/history", token=MAIN_TOKEN, tg_id=USER
                )
            else:
                code, result = _call(
                    server, "GET", "/api/sub-info", token=MAIN_TOKEN, tg_id=USER, params={"link": link}
                )

        assert code == 403 and "composite" in result.get("detail", "").lower(), (code, result)
        assert auth_calls == [], f"auth upsert ran before refusal: {auth_calls}"
        assert fetch_calls == [], f"fetch_sub_info ran before refusal: {fetch_calls}"
        assert provider_calls == [], f"provider ran before refusal: {provider_calls}"
        assert history_calls == [], f"history query ran before refusal: {history_calls}"
        assert dump(db) == before
        assert "SECRET-P6-" not in str(result) + caplog.text
        assert canary not in str(result) + caplog.text
    finally:
        db.close()


# ===========================================================================
# 2. Mini App 4 routes: numeric ID collisions, isolation, non-disclosure, premig
# ===========================================================================


@pytest.mark.parametrize("route", ["customs", "delete", "history", "sub_info"])
@pytest.mark.parametrize(
    "collision",
    [
        "test_collides_with_composite_ccp",
        "custom_collides_with_composite_testplan",
    ],
)
def test_miniapp_polymorphic_test_source_numeric_collision_controls(
    tmp_path, tmp_path_factory, monkeypatch, caplog, route, collision
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
    try:
        sid, cat = _seed_panel_and_cat(db)
        comp_pid = db.add_product(cat, "SECRET-P6-COLLIDE-PROD", 99_000)
        _mark_composite(db, "products", comp_pid)

        cpid = db.create_custom_config_product("CCP Row", sid, flat_price_per_gb=10_000)
        tpid = db.create_test_config_plan("Test Plan Row", "tp", sid, 256, 6)
        assert cpid == tpid == comp_pid

        if collision == "test_collides_with_composite_ccp":
            _mark_composite(db, "custom_config_products", cpid)
            source_kind = "test"
            link = "https://sub.example.invalid/legacy-test-collision"
        else:
            _mark_composite(db, "test_config_plans", tpid)
            source_kind = "custom_config"
            link = "https://sub.example.invalid/legacy-custom-collision"

        cc_id = db.add_custom_config(
            USER, sid, "leg_user", 5, 10, link, expires_at=_due_iso(15), source=source_kind, product_id=cpid
        )

        auth_calls, fetch_calls, provider_calls, history_calls = _setup_miniapp(server, db, monkeypatch)

        if route == "customs":
            code, result = _call(server, "GET", "/api/custom-configs", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and len(result) == 1
            assert result[0]["id"] == cc_id and result[0]["is_test"] is (source_kind == "test")
            assert result[0]["subscription_url"] == link
        elif route == "delete":
            code, result = _call(server, "DELETE", f"/api/custom-configs/{cc_id}", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result == {"status": "ok"}
            assert provider_calls == [("factory", sid), ("delete_user", "leg_user")]
            assert db.get_custom_config_owned(cc_id, USER) is None
        elif route == "history":
            code, result = _call(
                server, "GET", f"/api/custom-configs/{cc_id}/history", token=MAIN_TOKEN, tg_id=USER
            )
            assert code == 200 and len(result) == 1 and result[0]["event_type"] == "purchase"
            assert history_calls == [cc_id]
        else:
            code, result = _call(
                server, "GET", "/api/sub-info", token=MAIN_TOKEN, tg_id=USER, params={"link": link}
            )
            assert code == 200 and result == {"ok": False, "marker": link}
            assert fetch_calls == [link]

        assert len(auth_calls) == 1
        assert "SECRET-P6-" not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "case",
    [
        "delete_legacy_with_composite_test_sibling",
        "history_legacy_with_composite_test_sibling",
        "sub_info_legacy_with_composite_test_sibling",
        "customs_foreign_composite_test_isolated",
        "delete_foreign_composite_test_404",
        "history_foreign_composite_test_404",
        "sub_info_foreign_composite_test_403_forbidden",
        "invalid_sig_customs_401",
        "premigration_all_four_routes",
    ],
)
def test_miniapp_polymorphic_test_source_isolation_nondisclosure_and_premigration(
    tmp_path, tmp_path_factory, monkeypatch, case
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())

    if case == "premigration_all_four_routes":
        db = _open_main_db(tmp_path, migrated=False)
        try:
            sid, _ = _seed_panel_and_cat(db)
            tpid = db.create_test_config_plan("Premig Test", "pt", sid, 256, 6)
            link = "https://sub.example.invalid/premig-test-link"
            cc_id = db.add_custom_config(USER, sid, "premig_u", 1, 1, link, source="test", product_id=tpid)
            auth_calls, fetch_calls, provider_calls, history_calls = _setup_miniapp(server, db, monkeypatch)

            c1, r1 = _call(server, "GET", "/api/custom-configs", token=MAIN_TOKEN, tg_id=USER)
            assert c1 == 200 and len(r1) == 1 and r1[0]["is_test"] is True

            c2, r2 = _call(server, "GET", f"/api/custom-configs/{cc_id}/history", token=MAIN_TOKEN, tg_id=USER)
            assert c2 == 200 and len(r2) == 1

            c3, r3 = _call(server, "GET", "/api/sub-info", token=MAIN_TOKEN, tg_id=USER, params={"link": link})
            assert c3 == 200 and r3 == {"ok": False, "marker": link}

            c4, r4 = _call(server, "DELETE", f"/api/custom-configs/{cc_id}", token=MAIN_TOKEN, tg_id=USER)
            assert c4 == 200 and r4 == {"status": "ok"}
            assert db.get_custom_config_owned(cc_id, USER) is None
            assert len(auth_calls) == 4 and fetch_calls == [link] and len(provider_calls) == 2 and history_calls == [cc_id]
        finally:
            db.close()
        return

    db = _open_main_db(tmp_path, migrated=True)
    try:
        sid, _ = _seed_panel_and_cat(db)
        comp_tpid = db.create_test_config_plan("SECRET-P6-COMP-TEST", "ct", sid, 256, 6)
        _mark_composite(db, "test_config_plans", comp_tpid)
        leg_cpid = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=10_000)

        comp_owner = OTHER_USER if "foreign" in case else USER
        comp_link = "https://sub.example.invalid/SECRET-P6-COMP-LINK"
        comp_cc = db.add_custom_config(
            comp_owner, sid, "comp_test_u", 1, 1, comp_link, source="test", product_id=comp_tpid
        )
        leg_link = "https://sub.example.invalid/leg-user-link"
        leg_cc = db.add_custom_config(
            USER, sid, "leg_u", 10, 30, leg_link, source="custom_config", product_id=leg_cpid
        )

        auth_calls, fetch_calls, provider_calls, history_calls = _setup_miniapp(server, db, monkeypatch)

        if case == "invalid_sig_customs_401":
            before = dump(db)
            code, result = _call(
                server, "GET", "/api/custom-configs", init_data="user=%7B%22id%22%3A5101%7D&hash=bad"
            )
            assert code == 401 and "composite" not in str(result).lower()
            assert auth_calls == [] and dump(db) == before
        elif case == "customs_foreign_composite_test_isolated":
            code, result = _call(server, "GET", "/api/custom-configs", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and [r["id"] for r in result] == [leg_cc]
        elif case == "delete_legacy_with_composite_test_sibling":
            code, result = _call(server, "DELETE", f"/api/custom-configs/{leg_cc}", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result == {"status": "ok"}
            assert db.get_custom_config_owned(leg_cc, USER) is None
            assert db.get_custom_config_owned(comp_cc, USER) is not None
        elif case == "history_legacy_with_composite_test_sibling":
            code, result = _call(
                server, "GET", f"/api/custom-configs/{leg_cc}/history", token=MAIN_TOKEN, tg_id=USER
            )
            assert code == 200 and len(result) == 1 and history_calls == [leg_cc]
        elif case == "sub_info_legacy_with_composite_test_sibling":
            code, result = _call(
                server, "GET", "/api/sub-info", token=MAIN_TOKEN, tg_id=USER, params={"link": leg_link}
            )
            assert code == 200 and result == {"ok": False, "marker": leg_link} and fetch_calls == [leg_link]
        elif case == "delete_foreign_composite_test_404":
            code, result = _call(server, "DELETE", f"/api/custom-configs/{comp_cc}", token=MAIN_TOKEN, tg_id=USER)
            assert code == 404 and "composite" not in str(result).lower()
            assert provider_calls == [] and db.get_custom_config_owned(comp_cc, OTHER_USER) is not None
        elif case == "history_foreign_composite_test_404":
            code, result = _call(
                server, "GET", f"/api/custom-configs/{comp_cc}/history", token=MAIN_TOKEN, tg_id=USER
            )
            assert code == 404 and "composite" not in str(result).lower() and history_calls == []
        else:  # sub_info_foreign_composite_test_403_forbidden
            code, result = _call(
                server, "GET", "/api/sub-info", token=MAIN_TOKEN, tg_id=USER, params={"link": comp_link}
            )
            assert code == 403 and result == {"detail": "forbidden"} and fetch_calls == []
    finally:
        db.close()


# ===========================================================================
# 3. Mini App api_expiring: source='test' exclusion & collision controls
# ===========================================================================


@pytest.mark.parametrize(
    "case",
    [
        "due_composite_test_only_excluded_empty",
        "due_composite_test_excluded_does_not_block_due_legacy_custom",
        "due_legacy_custom_collides_with_composite_testplan_allowed",
        "due_legacy_test_collides_with_composite_ccp_excluded_bank_allowed",
    ],
)
def test_miniapp_expiring_test_source_exclusion_and_collision_controls(
    tmp_path, tmp_path_factory, monkeypatch, caplog, case
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
    try:
        sid, cat = _seed_panel_and_cat(db)
        exp = _due_iso(2)
        auth_calls, fetch_calls, _, _ = _setup_miniapp(server, db, monkeypatch)

        if case == "due_composite_test_only_excluded_empty":
            tpid = db.create_test_config_plan("SECRET-P6-EXP-TEST", "et", sid, 256, 6)
            _mark_composite(db, "test_config_plans", tpid)
            db.add_custom_config(
                USER, sid, "comp_exp_test", 1, 1, "https://sub.example.invalid/SECRET-P6-EXP-LINK",
                expires_at=exp, source="test", product_id=tpid,
            )
            code, result = _call(server, "GET", "/api/expiring", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result == []
            assert fetch_calls == [] and len(auth_calls) == 1
            assert "SECRET-P6-" not in str(result) + caplog.text
        elif case == "due_composite_test_excluded_does_not_block_due_legacy_custom":
            tpid = db.create_test_config_plan("SECRET-P6-EXP-TEST", "et", sid, 256, 6)
            _mark_composite(db, "test_config_plans", tpid)
            leg_cpid = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=10_000)
            db.add_custom_config(
                USER, sid, "comp_exp_test", 1, 1, "https://sub.example.invalid/SECRET-P6-EXP-LINK",
                expires_at=exp, source="test", product_id=tpid,
            )
            leg_link = "https://sub.example.invalid/legacy-due-custom"
            db.add_custom_config(
                USER, sid, "leg_due", 10, 30, leg_link, expires_at=exp, source="custom_config", product_id=leg_cpid
            )
            code, result = _call(server, "GET", "/api/expiring", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and len(result) == 1 and result[0]["link"] == leg_link
            assert fetch_calls == [leg_link]
            assert "SECRET-P6-" not in str(result) + caplog.text
        elif case == "due_legacy_custom_collides_with_composite_testplan_allowed":
            comp_tpid = db.create_test_config_plan("SECRET-P6-EXP-COLLIDE-TP", "ct", sid, 256, 6)
            _mark_composite(db, "test_config_plans", comp_tpid)
            leg_cpid = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=10_000)
            assert leg_cpid == comp_tpid
            leg_link = "https://sub.example.invalid/legacy-due-custom-collide"
            db.add_custom_config(
                USER, sid, "leg_due_c", 10, 30, leg_link, expires_at=exp, source="custom_config", product_id=leg_cpid
            )
            code, result = _call(server, "GET", "/api/expiring", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and len(result) == 1 and result[0]["link"] == leg_link
            assert fetch_calls == [leg_link]
        else:  # due_legacy_test_collides_with_composite_ccp_excluded_bank_allowed
            comp_cpid = db.create_custom_config_product("SECRET-P6-EXP-COLLIDE-CCP", sid, flat_price_per_gb=10_000)
            _mark_composite(db, "custom_config_products", comp_cpid)
            leg_tpid = db.create_test_config_plan("Legacy Test", "lt", sid, 256, 6)
            assert leg_tpid == comp_cpid
            db.add_custom_config(
                USER, sid, "leg_exp_test", 1, 1, "https://sub.example.invalid/leg-exp-test",
                expires_at=exp, source="test", product_id=leg_tpid,
            )
            leg_pid = db.add_product(cat, "Legacy Bank Plan", 100_000)
            bank_link = "https://sub.example.invalid/legacy-due-bank"
            db.add_configs(leg_pid, [bank_link])
            taken = db.take_unused_config(leg_pid, USER)
            oid = db.create_order(USER, leg_pid, 100_000)
            assert db.approve_order(oid, [taken["id"]])
            with db._get_conn() as conn:
                conn.execute("UPDATE configs SET expires_at=? WHERE id=?", (exp, taken["id"]))
            code, result = _call(server, "GET", "/api/expiring", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and len(result) == 1 and result[0]["link"] == bank_link
            assert fetch_calls == [bank_link]
    finally:
        db.close()


# ===========================================================================
# 4. Owner Web: api_admin_custom_config_delete & api_admin_custom_config_transfer
# ===========================================================================


def _setup_admin_web(tmp_path: Path, db: database.Database, monkeypatch):
    tmp_path.mkdir(parents=True, exist_ok=True)
    web = load_admin_panel(tmp_path)
    monkeypatch.setattr(web.MAIN_TENANT, "db", db)
    assert db.create_web_admin("owner", "synthetic-hash", role="owner") == 1
    effects: list[tuple] = []

    class _Provider:
        async def delete_user(self, username: str):
            effects.append(("remote_delete", username))

    def _provider(srv):
        effects.append(("factory", srv["id"]))
        return _Provider()

    monkeypatch.setattr(web, "get_provider", _provider)

    for method_name in (
        "delete_owned_custom_config",
        "transfer_custom_config",
        "add_custom_config_history",
        "log_admin_action",
    ):
        orig = getattr(db, method_name)

        def _wrap(*args, _name=method_name, _orig=orig, **kwargs):
            effects.append((_name, args))
            return _orig(*args, **kwargs)

        monkeypatch.setattr(db, method_name, _wrap)

    async def _fake_send(token, chat, text, **kwargs):
        effects.append(("notify", chat, text))
        return True

    monkeypatch.setattr(web, "tg_send", _fake_send)
    return web, effects


def _admin_call(web, operation: str, cc_id: int):
    async def _go():
        cookie = session_cookie(web.ADMIN_PANEL_SECRET, 1, "owner", "owner")
        headers = {"Cookie": f"panel_session={cookie}"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
            base_url="http://panel.test",
        ) as client:
            url = f"/api/custom-configs/{cc_id}"
            if operation == "delete":
                resp = await client.delete(url, headers=headers)
            else:
                resp = await client.post(
                    f"{url}/transfer", headers=headers, json={"target_telegram_id": TARGET_USER}
                )
            await drain_tasks()
            return resp

    return asyncio.run(_go())


@pytest.mark.parametrize("operation", ["delete", "transfer"])
@pytest.mark.parametrize("plan_state", ["active_composite_test_plan", "inactive_composite_test_plan"])
def test_admin_web_polymorphic_test_source_composite_refused(
    tmp_path, monkeypatch, caplog, operation, plan_state
):
    db = _open_main_db(tmp_path / "db", migrated=True, add_ccp_service_kind=True)
    try:
        sid, cat = _seed_panel_and_cat(db)
        canary = f"SECRET-P6-WEB-{operation.upper()}-{plan_state.upper()}"
        leg_pid = db.add_product(cat, "Legacy Catalog Decoy", 50_000)
        leg_cpid = db.create_custom_config_product("Legacy CCP Decoy", sid, flat_price_per_gb=10_000)
        tpid = db.create_test_config_plan(canary, "wt", sid, 256, 6)
        assert tpid == leg_cpid == leg_pid
        _mark_composite(db, "test_config_plans", tpid)
        if plan_state == "inactive_composite_test_plan":
            db.update_test_config_plan(tpid, is_active=0)

        cc_id = db.add_custom_config(
            USER, sid, "web_comp_test", 1, 1, f"https://sub.example.invalid/{canary}",
            source="test", product_id=tpid,
        )
        web, effects = _setup_admin_web(tmp_path / "web", db, monkeypatch)
        before = dump(db)

        with caplog.at_level("WARNING"):
            resp = _admin_call(web, operation, cc_id)

        assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
            resp.status_code,
            resp.json(),
        )
        assert effects == [], f"admin side effects ran before composite refusal: {effects}"
        assert dump(db) == before
        assert "SECRET-P6-" not in resp.text + caplog.text
        assert canary not in resp.text + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("operation", ["delete", "transfer"])
@pytest.mark.parametrize(
    "control",
    [
        "legacy_test_collides_with_composite_ccp",
        "legacy_custom_collides_with_composite_testplan",
        "premigration_custom_and_test",
    ],
)
def test_admin_web_polymorphic_test_source_collision_and_premigration_controls(
    tmp_path, monkeypatch, operation, control
):
    migrated = control != "premigration_custom_and_test"
    db = _open_main_db(
        tmp_path / "db", migrated=migrated, add_ccp_service_kind=migrated
    )
    try:
        sid, _ = _seed_panel_and_cat(db)
        web, effects = _setup_admin_web(tmp_path / "web", db, monkeypatch)

        if control == "premigration_custom_and_test":
            cpid = db.create_custom_config_product("Premig CCP", sid, flat_price_per_gb=10_000)
            tpid = db.create_test_config_plan("Premig Test", "pt", sid, 256, 6)
            cc_test = db.add_custom_config(
                USER, sid, "pm_test", 1, 1, "https://sub.example.invalid/pm-test", source="test", product_id=tpid
            )
            cc_custom = db.add_custom_config(
                USER, sid, "pm_custom", 10, 30, "https://sub.example.invalid/pm-custom",
                source="custom_config", product_id=cpid,
            )
            effects.clear()
            r_test = _admin_call(web, operation, cc_test)
            assert r_test.status_code == 403 and r_test.json()["detail"] == LEGACY_TEST_ERR
            assert "composite" not in r_test.json()["detail"].lower()
            assert effects == []

            r_custom = _admin_call(web, operation, cc_custom)
            assert r_custom.status_code == 200 and r_custom.json() == {"status": "ok"}
            assert effects != []
            return

        cpid = db.create_custom_config_product("CCP Row", sid, flat_price_per_gb=10_000)
        tpid = db.create_test_config_plan("Test Row", "tr", sid, 256, 6)
        assert cpid == tpid

        if control == "legacy_test_collides_with_composite_ccp":
            _mark_composite(db, "custom_config_products", cpid)
            cc_id = db.add_custom_config(
                USER, sid, "leg_test_web", 1, 1, "https://sub.example.invalid/leg-test-web",
                source="test", product_id=tpid,
            )
            effects.clear()
            before = dump(db)
            resp = _admin_call(web, operation, cc_id)
            assert resp.status_code == 403 and resp.json()["detail"] == LEGACY_TEST_ERR, (
                resp.status_code,
                resp.json(),
            )
            assert "composite" not in resp.json()["detail"].lower()
            assert effects == [] and dump(db) == before
        else:  # legacy_custom_collides_with_composite_testplan
            _mark_composite(db, "test_config_plans", tpid)
            cc_id = db.add_custom_config(
                USER, sid, "leg_custom_web", 10, 30, "https://sub.example.invalid/leg-custom-web",
                source="custom_config", product_id=cpid,
            )
            effects.clear()
            resp = _admin_call(web, operation, cc_id)
            assert resp.status_code == 200 and resp.json() == {"status": "ok"}, (resp.status_code, resp.json())
            if operation == "delete":
                assert db.get_custom_config_by_id(cc_id) is None
                assert any(e[0] == "remote_delete" for e in effects)
            else:
                assert db.get_custom_config_by_id(cc_id)["user_id"] == TARGET_USER
                assert any(e[0] == "notify" and e[1] == TARGET_USER for e in effects)
    finally:
        db.close()


# ===========================================================================
# 5. Mini App api_test_config_status (inactive composite test plan & controls)
# ===========================================================================


@pytest.mark.parametrize(
    "mode",
    [
        "used_inactive_composite_plan",
        "used_active_composite_plan_native",
        "unused_active_composite_plan_mixed_with_legacy",
    ],
)
def test_miniapp_test_config_status_inactive_composite_plan_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, mode
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
    try:
        sid, _ = _seed_panel_and_cat(db)
        canary = f"SECRET-P6-TRIAL-{mode.upper()}"
        link = f"https://sub.example.invalid/{canary}"
        leg_cpid = db.create_custom_config_product("Legacy CCP Decoy", sid, flat_price_per_gb=10_000)
        tpid = db.create_test_config_plan(canary, "tp", sid, 256, 6)
        assert tpid == leg_cpid
        _mark_composite(db, "test_config_plans", tpid)

        if mode == "used_inactive_composite_plan":
            db.update_test_config_plan(tpid, is_active=0)
            assert db.try_reserve_test_slot(USER, server.MAX_TEST_PER_USER)
            db.add_custom_config(USER, sid, "p6_trial_inact", 0.25, 0.25, link, source="test", product_id=tpid)
        elif mode == "used_active_composite_plan_native":
            assert db.try_reserve_test_slot(USER, server.MAX_TEST_PER_USER)
            db.add_custom_config(USER, sid, "p6_trial_act", 0.25, 0.25, link, source="test", product_id=tpid)
        else:  # unused_active_composite_plan_mixed_with_legacy
            db.create_test_config_plan("Legacy Active Trial", "la", sid, 128, 3)

        auth_calls, _, _, _ = _setup_miniapp(server, db, monkeypatch)
        before = dump(db)

        with caplog.at_level("WARNING"):
            code, result = _call(server, "GET", "/api/test-config", token=MAIN_TOKEN, tg_id=USER)

        assert code == 403 and "composite" in result.get("detail", "").lower(), (code, result)
        assert auth_calls == [], f"auth upsert ran before refusal: {auth_calls}"
        assert dump(db) == before
        assert "SECRET-P6-" not in str(result) + caplog.text
        assert canary not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "case",
    [
        "unused_with_only_inactive_composite_plan_and_active_legacy",
        "used_legacy_active_test_plan_collides_with_composite_ccp",
        "used_legacy_inactive_test_plan_collides_with_composite_ccp",
        "foreign_used_inactive_composite_does_not_block_legacy_user",
        "premigration_used_and_unused_status",
        "invalid_sig_used_inactive_composite_401",
    ],
)
def test_miniapp_test_config_status_controls_and_nondisclosure(
    tmp_path, tmp_path_factory, monkeypatch, caplog, case
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())

    if case == "premigration_used_and_unused_status":
        db = _open_main_db(tmp_path, migrated=False)
        try:
            sid, _ = _seed_panel_and_cat(db)
            tpid = db.create_test_config_plan("Premig Trial", "pt", sid, 256, 6)
            auth_calls, _, _, _ = _setup_miniapp(server, db, monkeypatch)

            c1, r1 = _call(server, "GET", "/api/test-config", token=MAIN_TOKEN, tg_id=USER)
            assert c1 == 200 and r1["used"] is False and r1["link"] is None
            assert [p["id"] for p in r1["plans"]] == [tpid]

            assert db.try_reserve_test_slot(USER, server.MAX_TEST_PER_USER)
            link = "https://sub.example.invalid/premig-trial-link"
            db.add_custom_config(USER, sid, "pm_trial", 0.25, 0.25, link, source="test", product_id=tpid)
            db.update_test_config_plan(tpid, is_active=0)
            c2, r2 = _call(server, "GET", "/api/test-config", token=MAIN_TOKEN, tg_id=USER)
            assert c2 == 200 and r2["used"] is True and r2["link"] == link and r2["plans"] == []
            assert len(auth_calls) == 2
        finally:
            db.close()
        return

    db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
    try:
        sid, cat = _seed_panel_and_cat(db)
        auth_calls, _, _, _ = _setup_miniapp(server, db, monkeypatch)

        if case == "unused_with_only_inactive_composite_plan_and_active_legacy":
            comp_tpid = db.create_test_config_plan("SECRET-P6-INACT-COMP", "ic", sid, 256, 6)
            _mark_composite(db, "test_config_plans", comp_tpid)
            db.update_test_config_plan(comp_tpid, is_active=0)
            leg_tpid = db.create_test_config_plan("Legacy Active Plan", "la", sid, 128, 3)

            code, result = _call(server, "GET", "/api/test-config", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result["used"] is False and result["link"] is None
            assert [p["id"] for p in result["plans"]] == [leg_tpid]
            assert "SECRET-P6-" not in str(result) + caplog.text
        elif case in (
            "used_legacy_active_test_plan_collides_with_composite_ccp",
            "used_legacy_inactive_test_plan_collides_with_composite_ccp",
        ):
            comp_pid = db.add_product(cat, "SECRET-P6-COLLIDE-PROD", 50_000)
            _mark_composite(db, "products", comp_pid)
            comp_cpid = db.create_custom_config_product("SECRET-P6-COLLIDE-CCP", sid, flat_price_per_gb=10_000)
            _mark_composite(db, "custom_config_products", comp_cpid)
            leg_tpid = db.create_test_config_plan("Legacy Trial Plan", "lt", sid, 256, 6)
            assert leg_tpid == comp_cpid == comp_pid
            if "inactive" in case:
                db.update_test_config_plan(leg_tpid, is_active=0)

            assert db.try_reserve_test_slot(USER, server.MAX_TEST_PER_USER)
            link = "https://sub.example.invalid/legacy-trial-collide-link"
            db.add_custom_config(USER, sid, "leg_trial_u", 0.25, 0.25, link, source="test", product_id=leg_tpid)

            code, result = _call(server, "GET", "/api/test-config", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result["used"] is True and result["link"] == link
            assert len(auth_calls) == 1
        elif case == "foreign_used_inactive_composite_does_not_block_legacy_user":
            comp_tpid = db.create_test_config_plan("SECRET-P6-FOR-INACT", "fi", sid, 256, 6)
            _mark_composite(db, "test_config_plans", comp_tpid)
            db.update_test_config_plan(comp_tpid, is_active=0)
            assert db.try_reserve_test_slot(OTHER_USER, server.MAX_TEST_PER_USER)
            db.add_custom_config(
                OTHER_USER, sid, "for_inact_u", 0.25, 0.25, "https://sub.example.invalid/SECRET-P6-FOR",
                source="test", product_id=comp_tpid,
            )
            leg_tpid = db.create_test_config_plan("Legacy Active Plan", "la", sid, 128, 3)

            code, result = _call(server, "GET", "/api/test-config", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result["used"] is False and [p["id"] for p in result["plans"]] == [leg_tpid]
            assert "SECRET-P6-" not in str(result) + caplog.text
        else:  # invalid_sig_used_inactive_composite_401
            comp_tpid = db.create_test_config_plan("SECRET-P6-SIG-INACT", "si", sid, 256, 6)
            _mark_composite(db, "test_config_plans", comp_tpid)
            db.update_test_config_plan(comp_tpid, is_active=0)
            assert db.try_reserve_test_slot(USER, server.MAX_TEST_PER_USER)
            db.add_custom_config(
                USER, sid, "sig_inact_u", 0.25, 0.25, "https://sub.example.invalid/SECRET-P6-SIG",
                source="test", product_id=comp_tpid,
            )
            before = dump(db)
            code, result = _call(
                server, "GET", "/api/test-config", init_data="user=%7B%22id%22%3A5101%7D&hash=bad"
            )
            assert code == 401 and "composite" not in str(result).lower()
            assert auth_calls == [] and dump(db) == before
    finally:
        db.close()
