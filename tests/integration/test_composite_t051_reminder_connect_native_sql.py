"""T050-CG-P01 (Part B, reminders & connection alerts): native SQL parent-record guards.

Exercises the unpatched ``database.py`` reminder and connection-alert SQL selectors
(``get_configs_due_for_renewal_reminder``, ``get_custom_configs_due_for_renewal_reminder``,
``get_configs_due_for_volume_reminder``, ``get_custom_configs_due_for_volume_reminder``,
``get_configs_due_for_connect_check``, ``get_custom_configs_due_for_connect_check``)
and the workers/direct row helpers in ``renewal_reminders.py`` and ``connect_alerts.py``
on real migrated (``composite.migrations.migrate``), optional ``custom_config_products``,
and pre-migration schemas without any synthetic ``configs.service_kind`` or
``custom_configs.service_kind`` column.
"""
from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests._harness.legacy_bot import RecordingBot, TelegramLog, use_synthetic_bot_settings

use_synthetic_bot_settings()

import connect_alerts
import database
import renewal_reminders
from composite import migrations
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 1001
OTHER_USER = 1002
GIB = 1024 ** 3
MIB = 1024 ** 2
FAR = "2030-01-01T00:00:00"

SECRET_BANK_URL = "https://sub.example.invalid/SECRET-P1-BANK"
SECRET_PROD_NAME = "SECRET-P1-PROD"
SECRET_NOUSER_URL = "https://sub.example.invalid/SECRET-P1-NOUSER"
SECRET_CUSER = "SECRET-P1-CUSER"
SECRET_CDISP = "SECRET-P1-CDISP"
SECRET_CUST_URL = "https://sub.example.invalid/SECRET-P1-CUST"

SECRET_TOKENS = (
    "SECRET-P1-BANK",
    "SECRET-P1-PROD",
    "SECRET-P1-NOUSER",
    "SECRET-P1-CUSER",
    "SECRET-P1-CDISP",
    "SECRET-P1-CUST",
)

_ALLOWED_FLAG_TABLES = {"configs", "custom_configs"}
_ALLOWED_FLAG_COLUMNS = {
    "renewal_reminder_sent",
    "volume_reminder_sent",
    "connect_alert_sent",
    "no_connect_alert_sent",
}


def _hours_ago_iso(hours: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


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


def _open_db(
    tmp_path: Path, *, migrated: bool = True, add_ccp_kind: bool = False
) -> database.Database:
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
    return db


def _assert_schema_shape(
    db: database.Database, *, migrated: bool, add_ccp_kind: bool
) -> None:
    assert "service_kind" not in _table_columns(db, "configs")
    assert "service_kind" not in _table_columns(db, "custom_configs")
    if not migrated:
        for tbl in ("products", "orders", "test_config_plans", "custom_config_products"):
            assert "service_kind" not in _table_columns(db, tbl)
    elif not add_ccp_kind:
        assert "service_kind" not in _table_columns(db, "custom_config_products")


def _fake_subs(monkeypatch, info_by_url: dict[str, dict]) -> list[str]:
    fetched: list[str] = []

    async def fake_fetch_sub_info(url: str) -> dict:
        fetched.append(url)
        return info_by_url.get(url, {"ok": False, "error": "unknown link"})

    monkeypatch.setattr(renewal_reminders, "fetch_sub_info", fake_fetch_sub_info)
    monkeypatch.setattr(connect_alerts, "fetch_sub_info", fake_fetch_sub_info)
    return fetched


def _configure_job(db: database.Database, job: str) -> dict:
    now = datetime.now(timezone.utc)
    if job == "expiry":
        db.set_setting("renewal_reminder_enabled", "1")
        db.set_setting("renewal_reminder_days_before", "5")
        return {
            "marker": "renewal",
            "zero_result": 0,
            "legacy_result": 1,
            "bank_selector": "get_configs_due_for_renewal_reminder",
            "custom_selector": "get_custom_configs_due_for_renewal_reminder",
            "flag_column": "renewal_reminder_sent",
            "sub_info": {
                "ok": True,
                "upload": 0,
                "download": 0,
                "total": 10 * GIB,
                "expire": (now + timedelta(days=3, hours=1)).timestamp(),
            },
            "run": lambda bot, database_obj: renewal_reminders.check_and_send_renewal_reminders(
                bot, database_obj
            ),
        }
    if job == "volume":
        db.set_setting("volume_reminder_enabled", "1")
        db.set_setting("volume_reminder_mode", "percent")
        db.set_setting("volume_reminder_percent", "80")
        return {
            "marker": "volume",
            "zero_result": 0,
            "legacy_result": 1,
            "bank_selector": "get_configs_due_for_volume_reminder",
            "custom_selector": "get_custom_configs_due_for_volume_reminder",
            "flag_column": "volume_reminder_sent",
            "sub_info": {
                "ok": True,
                "upload": 8 * GIB,
                "download": 0,
                "total": 10 * GIB,
                "expire": (now + timedelta(days=20)).timestamp(),
            },
            "run": lambda bot, database_obj: renewal_reminders.check_and_send_volume_reminders(
                bot, database_obj
            ),
        }
    if job == "connect":
        db.set_setting("connect_alert_enabled", "1")
        db.set_setting("no_connect_alert_enabled", "0")
        db.set_setting("connect_alert_threshold_mb", "1")
        return {
            "marker": "connect",
            "zero_result": (0, 0),
            "legacy_result": (1, 0),
            "bank_selector": "get_configs_due_for_connect_check",
            "custom_selector": "get_custom_configs_due_for_connect_check",
            "flag_column": "connect_alert_sent",
            "sub_info": {
                "ok": True,
                "upload": 2 * MIB,
                "download": 0,
                "total": 10 * GIB,
                "expire": (now + timedelta(days=20)).timestamp(),
            },
            "run": lambda bot, database_obj: connect_alerts.check_and_send_connect_alerts(
                bot, database_obj
            ),
        }
    if job == "no_connect":
        db.set_setting("connect_alert_enabled", "0")
        db.set_setting("no_connect_alert_enabled", "1")
        db.set_setting("no_connect_alert_hours", "24")
        db.set_setting("no_connect_alert_threshold_mb", "1")
        return {
            "marker": "connect",
            "zero_result": (0, 0),
            "legacy_result": (0, 1),
            "bank_selector": "get_configs_due_for_connect_check",
            "custom_selector": "get_custom_configs_due_for_connect_check",
            "flag_column": "no_connect_alert_sent",
            "sub_info": {
                "ok": True,
                "upload": 0,
                "download": 0,
                "total": 10 * GIB,
                "expire": (now + timedelta(days=20)).timestamp(),
            },
            "run": lambda bot, database_obj: connect_alerts.check_and_send_connect_alerts(
                bot, database_obj
            ),
        }
    raise AssertionError(f"Unknown job: {job}")


def _add_bank_config(
    db: database.Database,
    product_id: int,
    link: str,
    *,
    is_used: int = 1,
    user_id: int | None = BUYER,
    assigned_at: str | None = None,
    expires_at: str = FAR,
) -> int:
    db.add_configs(product_id, [link])
    with db._get_conn() as conn:
        config_id = conn.execute("SELECT id FROM configs WHERE link=?", (link,)).fetchone()["id"]
        conn.execute(
            "UPDATE configs SET is_used=?, assigned_user_id=?, assigned_at=?, expires_at=?, order_id=NULL WHERE id=?",
            (is_used, user_id, assigned_at, expires_at, config_id),
        )
    return config_id


def _add_custom_service(
    db: database.Database,
    server_id: int,
    username: str,
    link: str,
    *,
    user_id: int = BUYER,
    display_name: str | None = None,
    order_id: int | None = None,
    product_id: int | None = None,
    created_at: str | None = None,
    status: str = "active",
    source: str = "custom_config",
) -> int:
    cc_id = db.add_custom_config(
        user_id,
        server_id,
        username,
        10,
        30,
        link,
        order_id=order_id,
        expires_at=FAR,
        source=source,
        product_id=product_id,
    )
    with db._get_conn() as conn:
        conn.execute(
            "UPDATE custom_configs SET display_name=?, created_at=?, status=? WHERE id=?",
            (display_name, created_at or _hours_ago_iso(48), status, cc_id),
        )
    return cc_id


def _discount_codes(db: database.Database, source: str) -> list[sqlite3.Row]:
    with db._get_conn() as conn:
        return conn.execute(
            "SELECT * FROM discount_codes WHERE source=? ORDER BY id", (source,)
        ).fetchall()


def _row_flag(db: database.Database, table: str, row_id: int, column: str) -> int:
    assert table in _ALLOWED_FLAG_TABLES
    assert column in _ALLOWED_FLAG_COLUMNS
    with db._get_conn() as conn:
        return conn.execute(f"SELECT {column} FROM {table} WHERE id=?", (row_id,)).fetchone()[
            column
        ]


def _table_count(db: database.Database, table: str) -> int:
    assert table in _ALLOWED_FLAG_TABLES
    with db._get_conn() as conn:
        return conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]


def _assert_sanitized_warning(caplog, marker: str, message: str) -> None:
    warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
    assert any("composite" in m and marker in m for m in warnings), message
    for secret in SECRET_TOKENS:
        assert secret not in caplog.text, message


def _assert_legacy_effects(
    db: database.Database, job: str, target_table: str, target_id: int
) -> None:
    if job == "expiry":
        assert len(_discount_codes(db, "renewal_reminder")) == 1
        assert len(_discount_codes(db, "volume_reminder")) == 0
        assert _row_flag(db, target_table, target_id, "renewal_reminder_sent") == 1
    elif job == "volume":
        assert len(_discount_codes(db, "volume_reminder")) == 1
        assert len(_discount_codes(db, "renewal_reminder")) == 0
        if target_table == "configs":
            assert _row_flag(db, "configs", target_id, "volume_reminder_sent") == 1
        else:
            # Preserve known legacy custom-volume behavior: renewal_reminders.py:185 marks configs instead of custom_configs.
            assert _row_flag(db, "custom_configs", target_id, "volume_reminder_sent") == 0
    elif job == "connect":
        assert len(_discount_codes(db, "renewal_reminder")) == 0
        assert len(_discount_codes(db, "volume_reminder")) == 0
        assert _row_flag(db, target_table, target_id, "connect_alert_sent") == 1
    elif job == "no_connect":
        assert len(_discount_codes(db, "renewal_reminder")) == 0
        assert len(_discount_codes(db, "volume_reminder")) == 0
        assert _row_flag(db, target_table, target_id, "no_connect_alert_sent") == 1
    else:
        raise AssertionError(f"Unknown job: {job}")


@pytest.mark.parametrize("job", ["expiry", "volume", "connect", "no_connect"])
@pytest.mark.parametrize(
    "marker_source",
    [
        "product_marked",
        "forward_order_marked",
        "forward_order_product_marked",
        "reverse_order_marked",
    ],
)
def test_native_bank_parent_composite_refused(
    tmp_path, monkeypatch, caplog, job, marker_source
):
    db = _open_db(tmp_path, migrated=True, add_ccp_kind=False)
    try:
        _assert_schema_shape(db, migrated=True, add_ccp_kind=False)
        db.add_or_update_user(BUYER, "ali", "Ali")
        cat = db.add_category("Catalog")
        leg_prod = db.add_product(cat, "Legacy Bank Product", 100000)
        comp_prod = db.add_product(cat, SECRET_PROD_NAME, 100000)
        ts_48h = _hours_ago_iso(48)
        if marker_source == "product_marked":
            config_id = _add_bank_config(db, comp_prod, SECRET_BANK_URL, assigned_at=ts_48h)
            mark_sql = ("UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,))
        elif marker_source == "forward_order_marked":
            first_cfg = _add_bank_config(
                db, leg_prod, "https://sub.example.invalid/already-handled-1", assigned_at=ts_48h
            )
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE configs SET renewal_reminder_sent=1, volume_reminder_sent=1, "
                    "connect_alert_sent=1, no_connect_alert_sent=1 WHERE id=?",
                    (first_cfg,),
                )
            config_id = _add_bank_config(db, leg_prod, SECRET_BANK_URL, assigned_at=ts_48h)
            oid = db.create_order(BUYER, leg_prod, 200000, quantity=2)
            assert db.approve_order(oid, [first_cfg, config_id])
            assert db.get_order(oid)["config_id"] == first_cfg != config_id
            assert db.get_config_by_id(config_id)["order_id"] == oid
            mark_sql = ("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))
        elif marker_source == "forward_order_product_marked":
            first_cfg = _add_bank_config(
                db, leg_prod, "https://sub.example.invalid/already-handled-2", assigned_at=ts_48h
            )
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE configs SET renewal_reminder_sent=1, volume_reminder_sent=1, "
                    "connect_alert_sent=1, no_connect_alert_sent=1 WHERE id=?",
                    (first_cfg,),
                )
            config_id = _add_bank_config(db, leg_prod, SECRET_BANK_URL, assigned_at=ts_48h)
            oid = db.create_order(BUYER, comp_prod, 200000, quantity=2)
            assert db.approve_order(oid, [first_cfg, config_id])
            assert db.get_order(oid)["config_id"] == first_cfg != config_id
            assert db.get_config_by_id(config_id)["order_id"] == oid
            mark_sql = ("UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,))
        else:  # reverse_order_marked
            config_id = _add_bank_config(db, leg_prod, SECRET_BANK_URL, assigned_at=ts_48h)
            oid = db.create_order(BUYER, leg_prod, 100000)
            assert db.approve_order(oid, config_id)
            with db._get_conn() as conn:
                conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (config_id,))
            mark_sql = ("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))

        cfg = _configure_job(db, job)
        fetched = _fake_subs(monkeypatch, {SECRET_BANK_URL: cfg["sub_info"]})
        assert any(r["config_id"] == config_id for r in getattr(db, cfg["bank_selector"])())
        with db._get_conn() as conn:
            conn.execute(*mark_sql)
        before = dump(db)

        log = TelegramLog()
        with caplog.at_level("WARNING"):
            result = asyncio.run(cfg["run"](RecordingBot(log), db))

        assert result == cfg["zero_result"], (
            "t051 native bank composite refused before fetch/code/mark/send"
        )
        assert fetched == [], "t051 native bank composite refused before fetch/code/mark/send"
        assert log.events == [], "t051 native bank composite refused before fetch/code/mark/send"
        assert dump(db) == before, "t051 native bank composite refused before fetch/code/mark/send"
        _assert_sanitized_warning(caplog, cfg["marker"], "t051 native explicit sanitized refusal")
    finally:
        db.close()


@pytest.mark.parametrize("job", ["expiry", "volume"])
def test_native_bank_null_user_composite_refused(tmp_path, monkeypatch, caplog, job):
    db = _open_db(tmp_path, migrated=True, add_ccp_kind=False)
    try:
        _assert_schema_shape(db, migrated=True, add_ccp_kind=False)
        cat = db.add_category("Catalog")
        comp_prod = db.add_product(cat, SECRET_PROD_NAME, 100000)

        config_id = _add_bank_config(
            db,
            comp_prod,
            SECRET_NOUSER_URL,
            is_used=1,
            user_id=None,
            assigned_at=_hours_ago_iso(48),
        )

        cfg = _configure_job(db, job)
        fetched = _fake_subs(monkeypatch, {SECRET_NOUSER_URL: cfg["sub_info"]})
        assert any(r["config_id"] == config_id for r in getattr(db, cfg["bank_selector"])())
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,))
        before = dump(db)

        log = TelegramLog()
        with caplog.at_level("WARNING"):
            result = asyncio.run(cfg["run"](RecordingBot(log), db))

        assert result == 0, "t051 native bank null-user composite refused before mark/fetch/send"
        assert fetched == [], "t051 native bank null-user composite refused before mark/fetch/send"
        assert log.events == [], (
            "t051 native bank null-user composite refused before mark/fetch/send"
        )
        assert dump(db) == before, (
            "t051 native bank null-user composite refused before mark/fetch/send"
        )
        _assert_sanitized_warning(caplog, cfg["marker"], "t051 native explicit sanitized refusal")
    finally:
        db.close()


@pytest.mark.parametrize("job", ["expiry", "volume", "connect", "no_connect"])
@pytest.mark.parametrize(
    "marker_source",
    [
        "order_marked",
        "order_product_marked",
        "custom_product_direct_marked",
        "order_custom_product_marked",
    ],
)
def test_native_custom_parent_composite_refused(
    tmp_path, monkeypatch, caplog, job, marker_source
):
    add_ccp_kind = marker_source in ("custom_product_direct_marked", "order_custom_product_marked")
    db = _open_db(tmp_path, migrated=True, add_ccp_kind=add_ccp_kind)
    try:
        _assert_schema_shape(db, migrated=True, add_ccp_kind=add_ccp_kind)
        db.add_or_update_user(BUYER, "ali", "Ali")
        server_id = db.add_panel_server(
            "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
        )
        cat = db.add_category("Catalog")
        db.add_product(cat, "Legacy Product 1", 100000)
        db.add_product(cat, "Legacy Product 2", 100000)
        comp_prod = db.add_product(cat, SECRET_PROD_NAME, 100000)

        db.create_test_config_plan("Legacy Test Plan 1", "lt1", server_id, 1024, 24)
        db.create_test_config_plan("Legacy Test Plan 2", "lt2", server_id, 1024, 24)

        leg_ccp = db.create_custom_config_product(
            "Legacy Custom Plan", server_id, flat_price_per_gb=1000
        )
        comp_ccp = None
        if add_ccp_kind:
            comp_ccp = db.create_custom_config_product(
                "Composite Custom Plan", server_id, flat_price_per_gb=1000
            )

        ts_48h = _hours_ago_iso(48)
        if marker_source == "order_marked":
            oid = db.create_custom_config_order(
                BUYER, 10, SECRET_CUSER, server_id, 13000, custom_product_id=leg_ccp
            )
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?",
                    (oid,),
                )
            cc_id = _add_custom_service(
                db,
                server_id,
                SECRET_CUSER,
                SECRET_CUST_URL,
                display_name=SECRET_CDISP,
                order_id=oid,
                product_id=leg_ccp,
                created_at=ts_48h,
            )
            mark_sql = ("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))
        elif marker_source == "order_product_marked":
            oid = db.create_order(BUYER, comp_prod, 13000)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (oid,)
                )
            cc_id = _add_custom_service(
                db,
                server_id,
                SECRET_CUSER,
                SECRET_CUST_URL,
                display_name=SECRET_CDISP,
                order_id=oid,
                product_id=None,
                created_at=ts_48h,
            )
            mark_sql = ("UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,))
        elif marker_source == "custom_product_direct_marked":
            cc_id = _add_custom_service(
                db,
                server_id,
                SECRET_CUSER,
                SECRET_CUST_URL,
                display_name=SECRET_CDISP,
                order_id=None,
                product_id=comp_ccp,
                created_at=ts_48h,
            )
            mark_sql = (
                "UPDATE custom_config_products SET service_kind='composite' WHERE id=?",
                (comp_ccp,),
            )
        else:  # order_custom_product_marked
            oid = db.create_custom_config_order(
                BUYER, 10, SECRET_CUSER, server_id, 13000, custom_product_id=comp_ccp
            )
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (oid,)
                )
            cc_id = _add_custom_service(
                db,
                server_id,
                SECRET_CUSER,
                SECRET_CUST_URL,
                display_name=SECRET_CDISP,
                order_id=oid,
                product_id=None,
                created_at=ts_48h,
            )
            mark_sql = (
                "UPDATE custom_config_products SET service_kind='composite' WHERE id=?",
                (comp_ccp,),
            )

        cfg = _configure_job(db, job)
        fetched = _fake_subs(monkeypatch, {SECRET_CUST_URL: cfg["sub_info"]})
        assert any(r["config_id"] == cc_id for r in getattr(db, cfg["custom_selector"])())
        with db._get_conn() as conn:
            conn.execute(*mark_sql)
        before = dump(db)

        log = TelegramLog()
        with caplog.at_level("WARNING"):
            result = asyncio.run(cfg["run"](RecordingBot(log), db))

        assert result == cfg["zero_result"], (
            "t051 native custom composite refused before fetch/code/mark/send"
        )
        assert fetched == [], "t051 native custom composite refused before fetch/code/mark/send"
        assert log.events == [], "t051 native custom composite refused before fetch/code/mark/send"
        assert dump(db) == before, (
            "t051 native custom composite refused before fetch/code/mark/send"
        )
        _assert_sanitized_warning(caplog, cfg["marker"], "t051 native explicit sanitized refusal")
    finally:
        db.close()


@pytest.mark.parametrize("job", ["expiry", "volume", "connect"])
@pytest.mark.parametrize("source", ["pool", "custom"])
def test_native_direct_helper_narrow_row_refused(
    tmp_path, monkeypatch, caplog, job, source
):
    db = _open_db(tmp_path, migrated=True, add_ccp_kind=False)
    try:
        _assert_schema_shape(db, migrated=True, add_ccp_kind=False)
        db.add_or_update_user(BUYER, "ali", "Ali")
        ts_48h = _hours_ago_iso(48)

        prod_id = None
        order_id = None
        if source == "pool":
            cat = db.add_category("Catalog")
            prod_id = db.add_product(cat, SECRET_PROD_NAME, 100000)
            _add_bank_config(db, prod_id, SECRET_BANK_URL, assigned_at=ts_48h)
            sub_url = SECRET_BANK_URL
        else:
            server_id = db.add_panel_server(
                "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
            )
            order_id = db.create_custom_config_order(BUYER, 10, SECRET_CUSER, server_id, 13000)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?",
                    (order_id,),
                )
            _add_custom_service(
                db,
                server_id,
                SECRET_CUSER,
                SECRET_CUST_URL,
                display_name=SECRET_CDISP,
                order_id=order_id,
                created_at=ts_48h,
            )
            sub_url = SECRET_CUST_URL

        cfg = _configure_job(db, job)
        fetched = _fake_subs(monkeypatch, {sub_url: cfg["sub_info"]})

        selector = cfg["bank_selector"] if source == "pool" else cfg["custom_selector"]
        rows = getattr(db, selector)()
        assert len(rows) == 1
        row = rows[0]
        assert isinstance(row, sqlite3.Row)
        assert "service_kind" not in row.keys()

        with db._get_conn() as conn:
            if source == "pool":
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (prod_id,))
            else:
                conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (order_id,))

        before = dump(db)
        log = TelegramLog()
        bot = RecordingBot(log)
        with caplog.at_level("WARNING"):
            if job == "expiry":
                mark_fn = (
                    db.mark_renewal_reminder_sent
                    if source == "pool"
                    else db.mark_custom_config_renewal_reminder_sent
                )
                result = asyncio.run(renewal_reminders._send_single_reminder(bot, db, row, mark_fn))
                assert result is False, (
                    "t051 native direct helper composite refused before fetch/code/mark/send"
                )
            elif job == "volume":
                mark_fn = (
                    db.mark_volume_reminder_sent
                    if source == "pool"
                    else db.mark_custom_config_volume_reminder_sent
                )
                result = asyncio.run(
                    renewal_reminders._send_single_volume_reminder(bot, db, row, mark_fn)
                )
                assert result is False, (
                    "t051 native direct helper composite refused before fetch/code/mark/send"
                )
            else:  # connect
                result = asyncio.run(
                    connect_alerts._process_row(
                        bot, db, row, source == "custom", db.get_connect_alert_settings()
                    )
                )
                assert result == (False, False), (
                    "t051 native direct helper composite refused before fetch/code/mark/send"
                )

        assert fetched == [], (
            "t051 native direct helper composite refused before fetch/code/mark/send"
        )
        assert log.events == [], (
            "t051 native direct helper composite refused before fetch/code/mark/send"
        )
        assert dump(db) == before, (
            "t051 native direct helper composite refused before fetch/code/mark/send"
        )
        _assert_sanitized_warning(caplog, cfg["marker"], "t051 native explicit sanitized refusal")
    finally:
        db.close()


@pytest.mark.parametrize("job", ["expiry", "volume", "connect", "no_connect"])
@pytest.mark.parametrize("source", ["pool", "custom"])
def test_native_mixed_batch_continues_to_legacy(
    tmp_path, monkeypatch, caplog, job, source
):
    db = _open_db(tmp_path, migrated=True, add_ccp_kind=False)
    try:
        _assert_schema_shape(db, migrated=True, add_ccp_kind=False)
        db.add_or_update_user(BUYER, "ali", "Ali")
        ts_48h = _hours_ago_iso(48)
        legacy_url = "https://sub.example.invalid/legacy-next"

        if source == "pool":
            cat = db.add_category("Catalog")
            comp_prod = db.add_product(cat, SECRET_PROD_NAME, 100000)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,)
                )
            leg_prod = db.add_product(cat, "Legacy Product", 100000)
            comp_id = _add_bank_config(db, comp_prod, SECRET_BANK_URL, assigned_at=ts_48h)
            leg_id = _add_bank_config(db, leg_prod, legacy_url, assigned_at=ts_48h)
            comp_url = SECRET_BANK_URL
            table = "configs"
        else:
            server_id = db.add_panel_server(
                "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
            )
            comp_oid = db.create_custom_config_order(BUYER, 10, SECRET_CUSER, server_id, 13000)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='composite' WHERE id=?",
                    (comp_oid,),
                )
            comp_id = _add_custom_service(
                db,
                server_id,
                SECRET_CUSER,
                SECRET_CUST_URL,
                display_name=SECRET_CDISP,
                order_id=comp_oid,
                created_at=ts_48h,
            )
            leg_oid = db.create_custom_config_order(BUYER, 10, "legacy_next", server_id, 13000)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?",
                    (leg_oid,),
                )
            leg_id = _add_custom_service(
                db,
                server_id,
                "legacy_next",
                legacy_url,
                display_name="Legacy Next",
                order_id=leg_oid,
                created_at=ts_48h,
            )
            comp_url = SECRET_CUST_URL
            table = "custom_configs"

        assert comp_id < leg_id
        cfg = _configure_job(db, job)
        fetched = _fake_subs(
            monkeypatch,
            {comp_url: dict(cfg["sub_info"]), legacy_url: dict(cfg["sub_info"])},
        )

        log = TelegramLog()
        with caplog.at_level("WARNING"):
            result = asyncio.run(cfg["run"](RecordingBot(log), db))

        assert result == cfg["legacy_result"], (
            "t051 native mixed batch skips composite and continues to later legacy"
        )
        assert fetched == [legacy_url], (
            "t051 native mixed batch fetches only legacy url"
        )
        assert len(log.events) == 1 and log.events[0].chat_id == BUYER
        assert _row_flag(db, table, comp_id, cfg["flag_column"]) == 0
        if source == "custom" and job == "volume":
            assert _table_count(db, "configs") == 0
        _assert_legacy_effects(db, job, table, leg_id)
        _assert_sanitized_warning(caplog, cfg["marker"], "t051 native explicit sanitized refusal")
    finally:
        db.close()


@pytest.mark.parametrize("job", ["expiry", "volume", "connect", "no_connect"])
@pytest.mark.parametrize(
    "control",
    [
        "pre_migration_pool",
        "pre_migration_custom",
        "migrated_pool_custom_id_collision",
        "migrated_custom_pool_id_collision",
        "migrated_custom_product_namespace_collision",
    ],
)
def test_native_legacy_collision_and_premigration_controls(
    tmp_path, monkeypatch, job, control
):
    migrated = control not in ("pre_migration_pool", "pre_migration_custom")
    add_ccp_kind = control == "migrated_custom_product_namespace_collision"
    db = _open_db(tmp_path, migrated=migrated, add_ccp_kind=add_ccp_kind)
    try:
        _assert_schema_shape(db, migrated=migrated, add_ccp_kind=add_ccp_kind)
        db.add_or_update_user(BUYER, "ali", "Ali")
        db.add_or_update_user(OTHER_USER, "sara", "Sara")
        ts_48h = _hours_ago_iso(48)
        legacy_link = f"https://sub.example.invalid/legacy-{control}"

        inactive_link = "https://sub.example.invalid/inactive-comp-cust"
        unused_link = "https://sub.example.invalid/unused-comp-bank"

        if control == "pre_migration_pool":
            cat = db.add_category("Catalog")
            prod = db.add_product(cat, "PreMig Stock", 100000)
            target_id = _add_bank_config(db, prod, legacy_link, assigned_at=ts_48h)
            oid = db.create_order(BUYER, prod, 100000)
            assert db.approve_order(oid, target_id)
            target_table = "configs"
        elif control == "pre_migration_custom":
            server_id = db.add_panel_server(
                "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
            )
            ccp = db.create_custom_config_product(
                "PreMig Custom Plan", server_id, flat_price_per_gb=1000
            )
            oid = db.create_custom_config_order(
                BUYER, 10, "premig_custom", server_id, 13000, custom_product_id=ccp
            )
            assert db.approve_custom_config_order(oid)
            target_id = _add_custom_service(
                db,
                server_id,
                "premig_custom",
                legacy_link,
                order_id=oid,
                product_id=ccp,
                created_at=ts_48h,
            )
            target_table = "custom_configs"
        elif control == "migrated_pool_custom_id_collision":
            cat = db.add_category("Catalog")
            leg_prod = db.add_product(cat, "Legacy Stock", 100000)
            bank_id = _add_bank_config(db, leg_prod, legacy_link, assigned_at=ts_48h)

            server_id = db.add_panel_server(
                "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
            )
            comp_oid = db.create_custom_config_order(
                OTHER_USER, 10, "inactive_comp_cust", server_id, 13000
            )
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='composite' WHERE id=?",
                    (comp_oid,),
                )
            custom_id = _add_custom_service(
                db,
                server_id,
                "inactive_comp_cust",
                inactive_link,
                user_id=OTHER_USER,
                order_id=comp_oid,
                created_at=ts_48h,
                status="inactive",
            )
            assert bank_id == custom_id == 1
            target_id = bank_id
            target_table = "configs"
        elif control == "migrated_custom_pool_id_collision":
            cat = db.add_category("Catalog")
            comp_prod = db.add_product(cat, "Comp Stock", 100000)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,)
                )
            bank_id = _add_bank_config(
                db, comp_prod, unused_link, is_used=0, user_id=None, assigned_at=None
            )

            server_id = db.add_panel_server(
                "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
            )
            custom_id = _add_custom_service(
                db,
                server_id,
                "legacy_custom_1",
                legacy_link,
                order_id=None,
                product_id=None,
                created_at=ts_48h,
            )
            assert bank_id == custom_id == 1
            target_id = custom_id
            target_table = "custom_configs"
        else:  # migrated_custom_product_namespace_collision
            server_id = db.add_panel_server(
                "Test panel", "pasarguard", "https://panel.example.invalid", "admin", "not-a-secret"
            )
            cat = db.add_category("Catalog")
            p1 = db.add_product(cat, "Comp Product 1", 100000)
            ccp1 = db.create_custom_config_product(
                "Legacy Custom Plan 1", server_id, flat_price_per_gb=1000
            )
            tp1 = db.create_test_config_plan("Comp Test Plan 1", "tp", server_id, 1024, 24)
            assert p1 == ccp1 == tp1 == 1
            with db._get_conn() as conn:
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p1,))
                conn.execute(
                    "UPDATE test_config_plans SET service_kind='composite' WHERE id=?", (tp1,)
                )
                conn.execute(
                    "UPDATE custom_config_products SET service_kind='legacy' WHERE id=?", (ccp1,)
                )
            target_id = _add_custom_service(
                db,
                server_id,
                "legacy_ccp_1",
                legacy_link,
                order_id=None,
                product_id=ccp1,
                created_at=ts_48h,
            )
            target_table = "custom_configs"

        cfg = _configure_job(db, job)
        fetched = _fake_subs(
            monkeypatch,
            {
                legacy_link: dict(cfg["sub_info"]),
                inactive_link: dict(cfg["sub_info"]),
                unused_link: dict(cfg["sub_info"]),
            },
        )

        log = TelegramLog()
        result = asyncio.run(cfg["run"](RecordingBot(log), db))

        assert result == cfg["legacy_result"], (
            f"t051 native permitted control {control} must run normally"
        )
        assert fetched == [legacy_link]
        assert len(log.events) == 1 and log.events[0].chat_id == BUYER
        _assert_legacy_effects(db, job, target_table, target_id)

        if control == "migrated_pool_custom_id_collision":
            assert _row_flag(db, "custom_configs", 1, cfg["flag_column"]) == 0
        elif control == "migrated_custom_pool_id_collision" and job != "volume":
            # For volume, legacy _send_single_volume_reminder:185 marks configs by config_id.
            assert _row_flag(db, "configs", 1, cfg["flag_column"]) == 0
    finally:
        db.close()
