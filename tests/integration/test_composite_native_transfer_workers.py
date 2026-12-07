"""T051 owner-written native worker regressions after a real ownership transfer."""
import asyncio

import pytest

from tests._harness.legacy_bot import RecordingBot, TelegramLog
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration import test_composite_t051_auto_renewal_native_sql as auto
from tests.integration import test_composite_t051_reminder_connect_native_sql as native
import renewal_reminders


def transferred(env, marker, current_origin):
    db = env.db
    if marker == "custom_product":
        product = db.create_custom_config_product("Origin plan", env.server_id, flat_price_per_gb=1000)
        order = db.create_custom_config_order(native.BUYER, 10, "origin", env.server_id, 13000, custom_product_id=product)
        table = "custom_config_products"
    else:
        category = db.add_category("Origin catalog")
        product = db.add_product(category, "Origin plan", 13000)
        order = db.create_order(native.BUYER, product, 13000)
        table = "orders" if marker == "order" else "products"
    cid = auto._add_due_custom(db, env.server_id, order_id=order, username="transfer_service")
    with db._get_conn() as conn:
        conn.execute("UPDATE custom_configs SET created_at=? WHERE id=?", (native._hours_ago_iso(48), cid))
    assert db.transfer_custom_config(cid, native.BUYER, native.OTHER_USER)
    assert db.get_custom_config_by_id(cid)["user_id"] == native.OTHER_USER
    if current_origin:
        # Add a current-owner originating purchase; keep the old purchase intact.
        if marker == "custom_product":
            order = db.create_custom_config_order(native.OTHER_USER, 10, "origin_new", env.server_id, 13000, custom_product_id=product)
        else:
            order = db.create_order(native.OTHER_USER, product, 13000)
        with db._get_conn() as conn:
            conn.execute("UPDATE custom_configs SET order_id=? WHERE id=?", (order, cid))
    marked_id = order if marker == "order" else product
    with db._get_conn() as conn:
        conn.execute(f"UPDATE {table} SET service_kind='composite' WHERE id=?", (marked_id,))
    return cid


@pytest.mark.parametrize("job", ["expiry", "volume", "connect", "no_connect"])
@pytest.mark.parametrize("marker", ["order", "product", "custom_product"])
@pytest.mark.parametrize("current_origin", [False, True], ids=["former-owner", "current-owner"])
def test_transfer_native_notification(tmp_path, monkeypatch, caplog, job, marker, current_origin):
    env = auto._open_env(tmp_path, monkeypatch, add_ccp_kind=marker == "custom_product")
    try:
        cid = transferred(env, marker, current_origin)
        cfg = native._configure_job(env.db, job)
        fetched = native._fake_subs(monkeypatch, {"https://sub.example.invalid/legacy-auto": cfg["sub_info"]})
        rows = getattr(env.db, cfg["custom_selector"])()
        assert [row["config_id"] for row in rows] == [cid]
        before = dump(env.db)
        log = TelegramLog()
        result = asyncio.run(cfg["run"](RecordingBot(log), env.db))
        if current_origin:
            assert result == cfg["zero_result"], "current-owner composite origin must block notification"
            assert fetched == [] and log.events == []
            assert dump(env.db) == before
            assert "composite" in caplog.text.lower()
        else:
            assert result == cfg["legacy_result"], "former-owner-only marker must permit native legacy notification"
            assert fetched == ["https://sub.example.invalid/legacy-auto"]
            assert len(log.events) == 1 and log.events[0].chat_id == native.OTHER_USER
            native._assert_legacy_effects(env.db, job, "custom_configs", cid)
            if job in {"expiry", "volume"}:
                codes = native._discount_codes(env.db, "renewal_reminder" if job == "expiry" else "volume_reminder")
                assert str(native.OTHER_USER) in codes[0]["code"]
        assert env.db.get_custom_config_by_id(cid)["user_id"] == native.OTHER_USER
        assert env.db.get_order(1)["user_id"] == native.BUYER
    finally:
        env.db.close()


@pytest.mark.parametrize("marker", ["order", "product", "custom_product"])
@pytest.mark.parametrize("current_origin", [False, True], ids=["former-owner", "current-owner"])
@pytest.mark.parametrize("balance", [50000, 5000])
def test_transfer_native_auto_renewal(tmp_path, monkeypatch, caplog, marker, current_origin, balance):
    env = auto._open_env(tmp_path, monkeypatch, add_ccp_kind=marker == "custom_product")
    try:
        cid = transferred(env, marker, current_origin)
        env.db.add_wallet_credit(native.BUYER, 70000)
        env.db.add_wallet_credit(native.OTHER_USER, balance)
        assert [r["id"] for r in env.db.get_custom_configs_due_for_auto_renew()] == [cid]
        before = dump(env.db)
        old_expiry = env.db.get_custom_config_by_id(cid)["expires_at"]
        old_history = auto._history(env.db, cid)
        log = TelegramLog()
        result = asyncio.run(renewal_reminders.check_and_process_auto_renewals(RecordingBot(log), env.db))
        if current_origin:
            assert result == 0
            assert env.panel.calls == [] and log.events == []
            assert dump(env.db) == before, "current-owner composite origin must block every auto-renewal effect"
            assert "composite" in caplog.text.lower()
        elif balance == 50000:
            assert result == 1, "former-owner-only marker must permit native legacy renewal"
            assert env.panel.calls == [("update_user", env.server_id, "transfer_service", {"add_volume_gb": 10, "add_days": 30, "reset_usage": True})]
            assert env.db.get_wallet_credit(native.OTHER_USER) == 37000
            assert env.db.get_custom_config_by_id(cid)["expires_at"] > old_expiry
            assert auto._history(env.db, cid) == old_history + [
                ("renewal", "+0 گیگ / +30 روز"),
                ("auto_renew", "10 گیگ / 30 روز — 13,000 تومان از کیف پول"),
            ]
            assert len(log.events) == 1 and log.events[0].chat_id == native.OTHER_USER
        else:
            assert result == 0 and env.panel.calls == []
            assert env.db.get_wallet_credit(native.OTHER_USER) == balance
            assert env.db.get_custom_config_by_id(cid)["expires_at"] == old_expiry
            assert auto._history(env.db, cid) == old_history
            assert len(log.events) == 1 and log.events[0].chat_id == native.OTHER_USER
            assert env.db.get_custom_config_by_id(cid)["auto_renew_alert_date"]
        assert env.db.get_wallet_credit(native.BUYER) == 70000
        assert env.db.get_custom_config_by_id(cid)["user_id"] == native.OTHER_USER
        assert env.db.get_order(1)["user_id"] == native.BUYER
    finally:
        env.db.close()


@pytest.mark.parametrize("job", ["expiry", "volume"])
@pytest.mark.parametrize("link", ["forward", "reverse"])
@pytest.mark.parametrize("marker", ["legacy", "order", "product"])
def test_native_unassigned_bank_origin(tmp_path, monkeypatch, caplog, job, link, marker):
    db = native._open_db(tmp_path)
    try:
        db.add_or_update_user(native.BUYER, "buyer", "Buyer")
        category = db.add_category("Bank")
        bank_product = db.add_product(category, "Ordinary bank", 1000)
        origin_product = db.add_product(category, "Origin", 1000)
        cid = native._add_bank_config(db, bank_product, "https://sub.example.invalid/unassigned", user_id=None)
        oid = db.create_order(native.BUYER, origin_product, 1000)
        with db._get_conn() as conn:
            if link == "forward":
                conn.execute("UPDATE configs SET order_id=? WHERE id=?", (oid, cid))
            else:
                conn.execute("UPDATE orders SET config_id=? WHERE id=?", (cid, oid))
            if marker == "order":
                conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))
            elif marker == "product":
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (origin_product,))
        cfg = native._configure_job(db, job)
        assert [r["config_id"] for r in getattr(db, cfg["bank_selector"])()] == [cid]
        fetched = native._fake_subs(monkeypatch, {})
        before = dump(db)
        log = TelegramLog()
        assert asyncio.run(cfg["run"](RecordingBot(log), db)) == 0
        assert fetched == [] and log.events == []
        if marker == "legacy":
            assert native._row_flag(db, "configs", cid, cfg["flag_column"]) == 1
        else:
            assert dump(db) == before, "unassigned composite-linked bank row must refuse before no-owner mark"
            assert "composite" in caplog.text.lower()
    finally:
        db.close()
