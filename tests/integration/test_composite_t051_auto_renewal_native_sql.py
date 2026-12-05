"""T050-CG-P01 (Part A, sensitive/money): native SQL auto-renewal parent-record guards.

Exercises the unpatched ``database.py:get_custom_configs_due_for_auto_renew``
selector and ``renewal_reminders.check_and_process_auto_renewals`` on real
migrated (``composite.migrations.migrate``), optional ``custom_config_products``,
and pre-migration schemas with NO synthetic ``custom_configs.service_kind`` column.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import RecordingBot, TelegramLog, use_synthetic_bot_settings

use_synthetic_bot_settings()

import database
import panel_providers
import renewal_reminders
from composite import migrations
from panel_providers.base import PanelUserResult
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 1001
OTHER_USER = 1002
GIB = 1024 ** 3

SECRET_USER = "SECRET-AUTO-USER"
SECRET_DISPLAY = "SECRET-AUTO-DISPLAY"
SECRET_URL = "https://sub.example.invalid/SECRET-AUTO-URL"


def _table_columns(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _migrate_main_db(root: Path, db_path: Path) -> None:
    pre = root / "pre_upgrade"
    pre.mkdir()
    migrations.migrate(
        migrations.AuthorizedPaths(
            main=db_path,
            tenants=(),
            fsm=(),
            pre_upgrade_dir=pre,
            base_dir=root,
        ),
        expected_release="001-composite-subscriptions-p1",
    )


def _open_env(tmp_path: Path, monkeypatch, *, migrated: bool = True, add_ccp_kind: bool = False):
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    db.close()

    if migrated:
        _migrate_main_db(tmp_path, db_path)

    db = database.Database(str(db_path))
    if add_ccp_kind:
        with db._get_conn() as conn:
            conn.execute(
                "ALTER TABLE custom_config_products ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
            )

    db.add_or_update_user(BUYER, "ali", "Ali")
    db.add_or_update_user(OTHER_USER, "sara", "Sara")
    db.set_setting("renewal_price_per_gb", "1000")
    db.set_setting("renewal_price_per_day", "100")

    server_id = db.add_panel_server(
        "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
    )
    server = db.get_panel_server(server_id)
    panel = SimpleNamespace(calls=[])

    class Provider:
        async def update_user(self, username, **kwargs):
            panel.calls.append(("update_user", server["id"], username, kwargs))
            await asyncio.sleep(0)
            return PanelUserResult(username, "https://sub.example.invalid/" + username)

    monkeypatch.setattr(panel_providers, "get_provider", lambda _srv: Provider())
    return SimpleNamespace(db=db, db_path=db_path, server_id=server_id, panel=panel)


def _due_expiry() -> str:
    return (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=12)).isoformat()


def _add_due_custom(
    db: database.Database,
    server_id: int,
    *,
    user_id: int = BUYER,
    username: str = "legacy_auto",
    display_name: str | None = None,
    url: str = "https://sub.example.invalid/legacy-auto",
    order_id: int | None = None,
    product_id: int | None = None,
    source: str = "custom_config",
    auto_renew: int = 1,
    expires_at: str | None = None,
) -> int:
    cc_id = db.add_custom_config(
        user_id,
        server_id,
        username,
        10,
        30,
        url,
        order_id=order_id,
        expires_at=expires_at or _due_expiry(),
        source=source,
        product_id=product_id,
    )
    with db._get_conn() as conn:
        conn.execute(
            "UPDATE custom_configs SET auto_renew=?, enabled=1, display_name=? WHERE id=?",
            (auto_renew, display_name, cc_id),
        )
    return cc_id


def _seed_composite_parent_auto(env, marker_source: str, *, username: str = SECRET_USER) -> tuple[int, tuple[str, int]]:
    db = env.db
    cat = db.add_category("Catalog")
    legacy_prod = db.add_product(cat, "Legacy Product", 10000)
    comp_prod = db.add_product(cat, "Composite Product", 10000)
    legacy_ccp = db.create_custom_config_product("Legacy Custom Plan", env.server_id, flat_price_per_gb=1000)
    comp_ccp = db.create_custom_config_product("Composite Custom Plan", env.server_id, flat_price_per_gb=1000)
    comp_test_plan = db.create_test_config_plan("Composite Test Plan", "ctest", env.server_id, 1024, 24)

    if marker_source == "order_marked":
        oid = db.create_custom_config_order(BUYER, 10, username, env.server_id, 13000, custom_product_id=legacy_ccp)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (oid,))
        cc_id = _add_due_custom(
            db, env.server_id, username=username, display_name=SECRET_DISPLAY, url=SECRET_URL,
            order_id=oid, product_id=legacy_ccp, source="custom_config",
        )
        return cc_id, ("orders", oid)

    if marker_source == "order_product_marked":
        oid = db.create_order(BUYER, comp_prod, 13000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (oid,))
        cc_id = _add_due_custom(
            db, env.server_id, username=username, display_name=SECRET_DISPLAY, url=SECRET_URL,
            order_id=oid, product_id=None, source="custom_config",
        )
        return cc_id, ("products", comp_prod)

    if marker_source == "test_plan_marked":
        # Verify numeric ID collision: products.id==1 and custom_config_products.id==1 are legacy,
        # while test_config_plans.id==1 is composite.
        assert comp_test_plan == legacy_prod == legacy_ccp
        cc_id = _add_due_custom(
            db, env.server_id, username=username, display_name=SECRET_DISPLAY, url=SECRET_URL,
            order_id=None, product_id=comp_test_plan, source="test",
        )
        return cc_id, ("test_config_plans", comp_test_plan)

    if marker_source == "custom_product_direct_marked":
        cc_id = _add_due_custom(
            db, env.server_id, username=username, display_name=SECRET_DISPLAY, url=SECRET_URL,
            order_id=None, product_id=comp_ccp, source="custom_config",
        )
        return cc_id, ("custom_config_products", comp_ccp)

    if marker_source == "order_custom_product_marked":
        oid = db.create_custom_config_order(BUYER, 10, username, env.server_id, 13000, custom_product_id=comp_ccp)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (oid,))
        cc_id = _add_due_custom(
            db, env.server_id, username=username, display_name=SECRET_DISPLAY, url=SECRET_URL,
            order_id=oid, product_id=None, source="custom_config",
        )
        return cc_id, ("custom_config_products", comp_ccp)

    raise AssertionError(f"Unknown marker_source: {marker_source}")


def _mark_parent_composite(db: database.Database, table: str, row_id: int) -> None:
    assert table in {"products", "orders", "test_config_plans", "custom_config_products"}
    with db._get_conn() as conn:
        conn.execute(f"UPDATE {table} SET service_kind='composite' WHERE id=?", (row_id,))


def _history(db: database.Database, cc_id: int) -> list[tuple[str, str]]:
    with db._get_conn() as conn:
        rows = conn.execute(
            "SELECT event_type, detail FROM custom_config_history WHERE custom_config_id=? ORDER BY id ASC",
            (cc_id,),
        ).fetchall()
        return [(r["event_type"], r["detail"]) for r in rows]


def _service_row(db: database.Database, cc_id: int) -> dict:
    with db._get_conn() as conn:
        row = conn.execute("SELECT * FROM custom_configs WHERE id=?", (cc_id,)).fetchone()
        return dict(row)


@pytest.mark.parametrize(
    "marker_source",
    [
        "order_marked",
        "order_product_marked",
        "test_plan_marked",
        "custom_product_direct_marked",
        "order_custom_product_marked",
    ],
)
@pytest.mark.parametrize("balance", [50000, 5000])
def test_auto_renewal_native_parent_composite_refused(
    tmp_path, monkeypatch, caplog, marker_source, balance
):
    add_ccp = marker_source in ("custom_product_direct_marked", "order_custom_product_marked")
    env = _open_env(tmp_path, monkeypatch, migrated=True, add_ccp_kind=add_ccp)
    try:
        assert "service_kind" not in _table_columns(env.db, "custom_configs")
        if not add_ccp:
            assert "service_kind" not in _table_columns(env.db, "custom_config_products")

        env.db.add_wallet_credit(BUYER, balance)
        cc_id, (parent_tbl, parent_id) = _seed_composite_parent_auto(env, marker_source)
        # Confirm native unpatched DB row satisfies all legacy SQL eligibility predicates before marking parent.
        assert any(r["id"] == cc_id for r in env.db.get_custom_configs_due_for_auto_renew())
        _mark_parent_composite(env.db, parent_tbl, parent_id)

        before = dump(env.db)
        log = TelegramLog()
        with caplog.at_level("WARNING"):
            renewed = asyncio.run(
                renewal_reminders.check_and_process_auto_renewals(RecordingBot(log), env.db)
            )

        assert renewed == 0, "t051 native auto-renewal parent composite refused before panel/wallet/alert"
        assert env.panel.calls == [], "t051 native auto-renewal parent composite refused before panel/wallet/alert"
        assert log.events == [], "t051 native auto-renewal parent composite refused before panel/wallet/alert"
        assert env.db.get_wallet_credit(BUYER) == balance, "t051 native auto-renewal parent composite refused before panel/wallet/alert"
        assert dump(env.db) == before, "t051 native auto-renewal parent composite refused before panel/wallet/alert"

        warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        assert any("composite" in m and "auto" in m for m in warnings), "t051 native auto-renewal explicit sanitized refusal"
        for secret in (SECRET_USER, SECRET_DISPLAY, SECRET_URL):
            assert secret not in caplog.text, "t051 native auto-renewal sanitized log excludes secret fields"
    finally:
        env.db.close()


@pytest.mark.parametrize(
    "marker_source",
    ["order_marked", "test_plan_marked", "custom_product_direct_marked"],
)
def test_auto_renewal_native_mixed_batch_continues_to_legacy(
    tmp_path, monkeypatch, caplog, marker_source
):
    add_ccp = marker_source == "custom_product_direct_marked"
    env = _open_env(tmp_path, monkeypatch, migrated=True, add_ccp_kind=add_ccp)
    try:
        assert "service_kind" not in _table_columns(env.db, "custom_configs")
        env.db.add_wallet_credit(BUYER, 50000)

        # Insert composite-parent row FIRST (lower id) and legacy row SECOND (higher id).
        comp_cc, (parent_tbl, parent_id) = _seed_composite_parent_auto(env, marker_source)
        _mark_parent_composite(env.db, parent_tbl, parent_id)
        comp_before = _service_row(env.db, comp_cc)
        comp_hist_before = _history(env.db, comp_cc)

        legacy_cc = _add_due_custom(
            env.db,
            env.server_id,
            username="legacy_after_comp",
            display_name="Legacy Service",
            url="https://sub.example.invalid/legacy-after",
            order_id=None,
            product_id=None,
            source="custom_config",
        )
        assert comp_cc < legacy_cc

        log = TelegramLog()
        with caplog.at_level("WARNING"):
            renewed = asyncio.run(
                renewal_reminders.check_and_process_auto_renewals(RecordingBot(log), env.db)
            )

        assert renewed == 1, "t051 native auto-renewal mixed batch skips composite and renews later legacy"
        assert env.db.get_wallet_credit(BUYER) == 37000, "t051 native auto-renewal mixed batch debits only legacy"
        assert len(env.panel.calls) == 1 and env.panel.calls[0][2] == "legacy_after_comp"
        assert env.panel.calls[0][3] == {"add_volume_gb": 10, "add_days": 30, "reset_usage": True}

        assert _service_row(env.db, comp_cc) == comp_before, "t051 native auto-renewal mixed batch leaves composite untouched"
        assert _history(env.db, comp_cc) == comp_hist_before

        assert _service_row(env.db, legacy_cc)["duration_days"] == 60
        assert _history(env.db, legacy_cc)[1:] == [
            ("renewal", "+0 گیگ / +30 روز"),
            ("auto_renew", "10 گیگ / 30 روز — 13,000 تومان از کیف پول"),
        ]
        assert len(log.events) == 1 and log.events[0].chat_id == BUYER
        assert "Legacy Service" in log.events[0].text

        warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        assert any("composite" in m and "auto" in m for m in warnings), "t051 native auto-renewal explicit sanitized refusal"
        for secret in (SECRET_USER, SECRET_DISPLAY, SECRET_URL):
            assert secret not in caplog.text
    finally:
        env.db.close()


@pytest.mark.parametrize(
    "control",
    [
        "migrated_legacy_sufficient",
        "migrated_legacy_insufficient",
        "pre_migration_schema",
        "custom_vs_product_test_collision",
        "test_vs_custom_product_collision",
        "null_parents_legacy",
        "unrelated_foreign_composite",
    ],
)
def test_auto_renewal_native_legacy_and_collision_controls(tmp_path, monkeypatch, control):
    migrated = control != "pre_migration_schema"
    add_ccp = control in ("custom_vs_product_test_collision", "test_vs_custom_product_collision")
    env = _open_env(tmp_path, monkeypatch, migrated=migrated, add_ccp_kind=add_ccp)
    try:
        assert "service_kind" not in _table_columns(env.db, "custom_configs")
        if not migrated:
            for tbl in ("products", "orders", "test_config_plans", "custom_config_products"):
                assert "service_kind" not in _table_columns(env.db, tbl)

        balance = 5000 if control == "migrated_legacy_insufficient" else 50000
        env.db.add_wallet_credit(BUYER, balance)

        cat = env.db.add_category("Catalog")
        p1 = env.db.add_product(cat, "Product 1", 10000)
        ccp1 = env.db.create_custom_config_product("Custom Plan 1", env.server_id, flat_price_per_gb=1000)
        tp1 = env.db.create_test_config_plan("Test Plan 1", "t1", env.server_id, 1024, 24)
        assert p1 == ccp1 == tp1

        if control in ("migrated_legacy_sufficient", "migrated_legacy_insufficient"):
            oid = env.db.create_custom_config_order(BUYER, 10, "leg_u", env.server_id, 13000, custom_product_id=ccp1)
            with env.db._get_conn() as conn:
                conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (oid,))
            cc_id = _add_due_custom(env.db, env.server_id, username="leg_u", order_id=oid, product_id=ccp1)
        elif control == "pre_migration_schema":
            oid = env.db.create_order(BUYER, p1, 13000)
            cc_id = _add_due_custom(env.db, env.server_id, username="premig_u", order_id=oid, product_id=ccp1)
        elif control == "custom_vs_product_test_collision":
            with env.db._get_conn() as conn:
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p1,))
                conn.execute("UPDATE test_config_plans SET service_kind='composite' WHERE id=?", (tp1,))
                conn.execute("UPDATE custom_config_products SET service_kind='legacy' WHERE id=?", (ccp1,))
            cc_id = _add_due_custom(
                env.db, env.server_id, username="custom_ok", order_id=None, product_id=ccp1, source="custom_config"
            )
        elif control == "test_vs_custom_product_collision":
            with env.db._get_conn() as conn:
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p1,))
                conn.execute("UPDATE custom_config_products SET service_kind='composite' WHERE id=?", (ccp1,))
                conn.execute("UPDATE test_config_plans SET service_kind='legacy' WHERE id=?", (tp1,))
            cc_id = _add_due_custom(
                env.db, env.server_id, username="test_ok", order_id=None, product_id=tp1, source="test"
            )
        elif control == "null_parents_legacy":
            cc_id = _add_due_custom(
                env.db, env.server_id, username="null_parent_ok", order_id=None, product_id=None, source="custom_config"
            )
        else:  # unrelated_foreign_composite
            foreign_order = env.db.create_order(OTHER_USER, p1, 13000)
            with env.db._get_conn() as conn:
                conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (foreign_order,))
            _add_due_custom(
                env.db,
                env.server_id,
                user_id=OTHER_USER,
                username="foreign_comp_off",
                order_id=foreign_order,
                auto_renew=0,
            )
            cc_id = _add_due_custom(
                env.db, env.server_id, username="buyer_legacy_ok", order_id=None, product_id=None
            )

        log = TelegramLog()
        renewed = asyncio.run(
            renewal_reminders.check_and_process_auto_renewals(RecordingBot(log), env.db)
        )

        if control == "migrated_legacy_insufficient":
            assert renewed == 0, "t051 native auto-renewal legacy insufficient balance keeps low-balance path"
            assert env.panel.calls == []
            assert env.db.get_wallet_credit(BUYER) == 5000
            assert len(log.events) == 1 and log.events[0].chat_id == BUYER
            assert _service_row(env.db, cc_id)["auto_renew_alert_date"] == datetime.now(timezone.utc).date().isoformat()
        else:
            assert renewed == 1, f"t051 native auto-renewal permitted control {control} must renew"
            assert env.db.get_wallet_credit(BUYER) == 37000
            assert len(env.panel.calls) == 1
            assert env.panel.calls[0][3] == {"add_volume_gb": 10, "add_days": 30, "reset_usage": True}
            assert _service_row(env.db, cc_id)["duration_days"] == 60
            assert _history(env.db, cc_id)[1:] == [
                ("renewal", "+0 گیگ / +30 روز"),
                ("auto_renew", "10 گیگ / 30 روز — 13,000 تومان از کیف پول"),
            ]
            assert len(log.events) == 1 and log.events[0].chat_id == BUYER
    finally:
        env.db.close()
