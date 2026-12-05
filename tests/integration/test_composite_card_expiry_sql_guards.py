"""T050-CG-P02 (sensitive money/payment/authority): global card-to-card expiry SQL & callers.

Exercises ``database.py:6055`` (``expire_stale_card_to_card_invoices``) directly
and via all four permitted legacy caller entry points:
- ``handlers_user.py:334`` ``cb_check_card_auto``
- ``miniapp/server.py:3340`` ``api_card_auto_invoice_status``
- ``card_to_card_payment.py:119`` ``match_and_complete``
- ``miniapp/server.py:3351`` ``api_sms_forwarder_webhook`` (both matched & unmatched SMS)

while another owner holds a stale pending composite-linked card-to-card invoice.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
import json
import logging
from pathlib import Path
import re

import httpx
import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery,
    FakeMessage,
    FakeUser,
    TelegramLog,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

import card_to_card_payment
import database
import handlers_user
from composite import migrations
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _init_data, mini
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_card_status_guards import PENDING, REVIEW

OWNER = 9001
USER_LEG = 5101
USER_LEG2 = 5102
USER_COMP = 5201

SECRET_CARD = "6037-9975-SECRET-CARD"
SECRET_URL = "https://sub.example.invalid/SECRET-C2C-URL"
SECRET_TOKEN = "SECRET-SMS-WEBHOOK-TOKEN"


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 5, 12, 0, 0)


NOW = Clock.utcnow().isoformat()
PAST = "2026-12-05T11:59:59"
EQUAL = NOW
FUTURE = "2026-12-05T12:00:01"
OLD_UPDATED = "2026-11-01T00:00:00"
OLD_COMPLETED_UPDATED = "2026-11-02T00:00:00"
OLD_REVIEW_UPDATED = "2026-11-03T00:00:00"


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
        expected_release="001-composite-subscriptions-p2",
    )


def _open_db(tmp_path: Path, monkeypatch, *, migrated: bool = True, add_ccp_kind: bool = False) -> database.Database:
    monkeypatch.setattr(database, "datetime", Clock)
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
    for uid in (USER_LEG, USER_LEG2, USER_COMP):
        db.add_or_update_user(uid, f"u{uid}", "U")
    return db


def _invoices(db: database.Database) -> dict[int, dict]:
    with db._get_conn() as conn:
        return {
            r["id"]: dict(r)
            for r in conn.execute("SELECT * FROM card_to_card_invoices ORDER BY id").fetchall()
        }


def _non_invoice_dump(db: database.Database) -> list[str]:
    return [x for x in dump(db) if not x.startswith('INSERT INTO "card_to_card_invoices"')]


def _add_invoice(
    db: database.Database,
    card_id: int,
    *,
    kind: str,
    ref_id: int,
    user_id: int,
    amount_toman: int,
    expires_at: str,
    status: str = "pending",
    updated_at: str | None = None,
) -> int:
    iid = db.create_card_to_card_invoice(
        card_id, kind, ref_id, user_id, amount_toman - 10, amount_toman, expires_at
    )
    with db._get_conn() as conn:
        conn.execute(
            "UPDATE card_to_card_invoices SET status=?, updated_at=? WHERE id=?",
            (status, updated_at, iid),
        )
    return iid


def _seed_composite_ref(db: database.Database, case: str) -> tuple[str, int, int]:
    """Return (kind, ref_id, owner_user_id) for the selected direct-SQL test case."""
    sid = db.add_panel_server("Synthetic", "marzban", "https://panel.example.invalid", "admin", "secret")
    cat = db.add_category("Catalog")
    leg_prod = db.add_product(cat, "Legacy Product", 10000)
    comp_prod = db.add_product(cat, "Composite Product", 10000)
    if "service_kind" in _table_columns(db, "products"):
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,))

    leg_ccp = db.create_custom_config_product("Legacy Custom Plan", sid, flat_price_per_gb=1000)
    comp_ccp = db.create_custom_config_product("Composite Custom Plan", sid, flat_price_per_gb=1000)
    if "service_kind" in _table_columns(db, "custom_config_products"):
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE custom_config_products SET service_kind='composite' WHERE id=?", (comp_ccp,)
            )

    if case in ("order_marked", "protected_equal_not_eligible"):
        oid = db.create_order(USER_COMP, leg_prod, 10000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))
        return "order", oid, USER_COMP

    if case == "order_product_marked":
        oid = db.create_order(USER_COMP, comp_prod, 10000)
        return "order", oid, USER_COMP

    if case == "custom_purchase_product_marked":
        oid = db.create_custom_config_order(USER_COMP, 10, "cust_buy", sid, 10000, custom_product_id=comp_ccp)
        return "order", oid, USER_COMP

    if case == "pool_renewal_product_marked":
        db.add_configs(comp_prod, [SECRET_URL])
        taken = db.take_unused_configs(comp_prod, USER_COMP, 1)
        cfg_id = taken[0]["id"]
        oid = db.create_renewal_order(USER_COMP, "config", cfg_id, "full", 10, 30, 10000)
        return "order", oid, USER_COMP

    if case == "custom_renewal_origin_order_marked":
        orig_oid = db.create_custom_config_order(USER_COMP, 10, "cust_orig", sid, 10000, custom_product_id=leg_ccp)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (orig_oid,))
        cc_id = db.add_custom_config(
            USER_COMP, sid, "cust_orig", 10, 30, SECRET_URL, order_id=orig_oid, product_id=leg_ccp
        )
        ren_oid = db.create_renewal_order(USER_COMP, "custom", cc_id, "full", 10, 30, 10000)
        return "order", ren_oid, USER_COMP

    if case == "fixed_request_product_marked":
        rid = db.create_reseller_request(
            USER_COMP,
            0,
            "Fixed composite request",
            supply_model="fixed_product",
            supply_product_id=comp_prod,
            supply_qty=2,
            bot_choice="none",
        )
        return "reseller_request", rid, USER_COMP

    if case == "wallet_topup_collision_past":
        # Same owner owns both the colliding composite order/request and the permitted wallet_topup invoice.
        comp_oid = db.create_order(USER_LEG, comp_prod, 10000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (comp_oid,))
        comp_rid = db.create_reseller_request(
            USER_LEG,
            0,
            "Fixed composite collision",
            supply_model="fixed_product",
            supply_product_id=comp_prod,
            supply_qty=1,
            bot_choice="none",
        )
        assert comp_oid == comp_rid
        return "wallet_topup", comp_oid, USER_LEG

    if case == "nonfixed_request_collision_past":
        comp_oid = db.create_order(USER_LEG, comp_prod, 10000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (comp_oid,))
        rid = db.create_reseller_request(
            USER_LEG,
            10,
            "Volume credit request",
            supply_model="volume_credit",
            supply_product_id=comp_prod,
            supply_qty=0,
            bot_choice="none",
        )
        assert rid == comp_oid
        return "reseller_request", rid, USER_LEG

    if case == "fixed_legacy_order_collision_past":
        comp_oid = db.create_order(USER_LEG, comp_prod, 10000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (comp_oid,))
        rid = db.create_reseller_request(
            USER_LEG,
            0,
            "Fixed legacy request",
            supply_model="fixed_product",
            supply_product_id=leg_prod,
            supply_qty=2,
            bot_choice="none",
        )
        assert rid == comp_oid
        return "reseller_request", rid, USER_LEG

    # Ordinary legacy order controls (past/equal/future/completed/manual_review/pre_migration)
    oid = db.create_order(USER_LEG, leg_prod, 10000)
    return "order", oid, USER_LEG


PROTECTED_DIRECT_CASES = (
    "order_marked",
    "order_product_marked",
    "custom_purchase_product_marked",
    "pool_renewal_product_marked",
    "custom_renewal_origin_order_marked",
    "fixed_request_product_marked",
)
CONTROL_DIRECT_CASES = (
    "legacy_order_past",
    "legacy_order_equal",
    "legacy_order_future",
    "legacy_completed_past",
    "legacy_manual_review_past",
    "protected_equal_not_eligible",
    "wallet_topup_collision_past",
    "nonfixed_request_collision_past",
    "fixed_legacy_order_collision_past",
    "pre_migration_schema_past",
)


@pytest.mark.parametrize("case", (*PROTECTED_DIRECT_CASES, *CONTROL_DIRECT_CASES))
def test_expire_stale_card_to_card_invoices_direct_sql(tmp_path, monkeypatch, caplog, case):
    migrated = case != "pre_migration_schema_past"
    add_ccp = case == "custom_purchase_product_marked"
    db = _open_db(tmp_path, monkeypatch, migrated=migrated, add_ccp_kind=add_ccp)
    try:
        if not migrated:
            for tbl in ("products", "orders", "test_config_plans", "custom_config_products"):
                assert "service_kind" not in _table_columns(db, tbl)
        assert "service_kind" not in _table_columns(db, "card_to_card_invoices")

        card = db.create_card_to_card_card(SECRET_CARD, "Holder", "Bank")
        kind, ref_id, owner_id = _seed_composite_ref(db, case)

        # Keep invoice IDs disjoint from ref_id/order IDs.
        anchor_cat = db.add_category("Anchor")
        anchor_prod = db.add_product(anchor_cat, "Anchor Legacy", 5000)
        ord_sibling_id = db.create_order(USER_LEG2, anchor_prod, 5000)
        with db._get_conn() as conn:
            conn.execute(
                "INSERT INTO card_to_card_invoices "
                "(id, card_id, kind, ref_id, user_id, base_amount_toman, amount_toman, status, expires_at, updated_at) "
                "VALUES (100, ?, 'wallet_topup', 99999, ?, 500, 501, 'completed', ?, ?)",
                (card, USER_LEG2, PAST, OLD_COMPLETED_UPDATED),
            )

        status = (
            "completed"
            if case == "legacy_completed_past"
            else "manual_review"
            if case == "legacy_manual_review_past"
            else "pending"
        )
        expires_at = (
            EQUAL
            if case in ("legacy_order_equal", "protected_equal_not_eligible")
            else FUTURE
            if case == "legacy_order_future"
            else PAST
        )
        initial_updated = (
            OLD_COMPLETED_UPDATED
            if case == "legacy_completed_past"
            else OLD_REVIEW_UPDATED
            if case == "legacy_manual_review_past"
            else OLD_UPDATED
        )

        chosen = _add_invoice(
            db,
            card,
            kind=kind,
            ref_id=ref_id,
            user_id=owner_id,
            amount_toman=2045,
            expires_at=expires_at,
            status=status,
            updated_at=initial_updated,
        )
        ordinary_stale = _add_invoice(
            db,
            card,
            kind="order",
            ref_id=ord_sibling_id,
            user_id=USER_LEG2,
            amount_toman=3045,
            expires_at=PAST,
            status="pending",
            updated_at=None,
        )
        fresh_sibling = _add_invoice(
            db,
            card,
            kind="order",
            ref_id=ord_sibling_id,
            user_id=USER_LEG2,
            amount_toman=4045,
            expires_at=FUTURE,
            status="pending",
            updated_at=None,
        )
        assert chosen not in (ref_id, ord_sibling_id)

        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)

        expected = {k: dict(v) for k, v in before.items()}
        expected[ordinary_stale].update(status="manual_review", updated_at=NOW)
        should_expire_chosen = case in (
            "legacy_order_past",
            "wallet_topup_collision_past",
            "nonfixed_request_collision_past",
            "fixed_legacy_order_collision_past",
            "pre_migration_schema_past",
        )
        if should_expire_chosen:
            expected[chosen].update(status="manual_review", updated_at=NOW)

        with caplog.at_level(logging.WARNING):
            result = db.expire_stale_card_to_card_invoices()

        assert result is None
        assert _invoices(db) == expected, (
            "card expiry SQL must preserve stale composite bytes/updated_at while expiring eligible legacy rows"
        )
        assert _non_invoice_dump(db) == before_non_inv, (
            "card expiry SQL must preserve all non-invoice SQL tables and sequences"
        )

        warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        if case in PROTECTED_DIRECT_CASES:
            assert any("composite" in m for m in warnings), (
                "card expiry SQL must log explicit sanitized composite warning when skipping eligible protected invoice"
            )
            for secret in (SECRET_CARD, SECRET_URL):
                assert secret not in caplog.text
        else:
            assert not any("composite" in m for m in warnings), (
                "card expiry SQL must not emit composite skip warning when no protected invoice is eligible"
            )
    finally:
        db.close()


def _seed_caller_fixture(db: database.Database, *, legacy_stale: bool, legacy_kind: str = "order"):
    card = db.create_card_to_card_card(SECRET_CARD, "Holder", "Bank")
    cat = db.add_category("Catalog")
    leg_prod = db.add_product(cat, "Legacy Product", 10000)
    comp_prod = db.add_product(cat, "Composite Product", 10000)
    with db._get_conn() as conn:
        conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (comp_prod,))

    comp_oid = db.create_order(USER_COMP, comp_prod, 10000)
    with db._get_conn() as conn:
        conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (comp_oid,))

    leg_oid = db.create_order(USER_LEG, leg_prod, 10000)
    leg2_oid = db.create_order(USER_LEG2, leg_prod, 10000)
    same_owner_comp_oid = db.create_order(USER_LEG, comp_prod, 10000)
    with db._get_conn() as conn:
        conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (same_owner_comp_oid,))

    # Disjoint invoice IDs from order IDs
    with db._get_conn() as conn:
        conn.execute(
            "INSERT INTO card_to_card_invoices "
            "(id, card_id, kind, ref_id, user_id, base_amount_toman, amount_toman, status, expires_at, updated_at) "
            "VALUES (200, ?, 'wallet_topup', 88888, ?, 500, 501, 'completed', ?, ?)",
            (card, USER_LEG2, PAST, OLD_COMPLETED_UPDATED),
        )

    comp_iid = _add_invoice(
        db,
        card,
        kind="order",
        ref_id=comp_oid,
        user_id=USER_COMP,
        amount_toman=2045,
        expires_at=PAST,
        status="pending",
        updated_at=OLD_UPDATED,
    )
    leg2_iid = _add_invoice(
        db,
        card,
        kind="order",
        ref_id=leg2_oid,
        user_id=USER_LEG2,
        amount_toman=3045,
        expires_at=PAST,
        status="pending",
        updated_at=None,
    )
    leg_ref = same_owner_comp_oid if legacy_kind == "wallet_topup" else leg_oid
    leg_iid = _add_invoice(
        db,
        card,
        kind=legacy_kind,
        ref_id=leg_ref,
        user_id=USER_LEG,
        amount_toman=1023,
        expires_at=PAST if legacy_stale else FUTURE,
        status="pending",
        updated_at=None,
    )
    return comp_iid, leg_iid, leg2_iid


@pytest.mark.parametrize(
    "mode",
    ["tg_check_legacy_stale", "tg_check_legacy_fresh", "tg_check_wallet_collision"],
)
def test_cb_check_card_auto_legacy_preserves_other_owners_stale_composite(
    tmp_path, monkeypatch, caplog, mode
):
    db = _open_db(tmp_path, monkeypatch, migrated=True)
    try:
        legacy_stale = mode != "tg_check_legacy_fresh"
        legacy_kind = "wallet_topup" if mode == "tg_check_wallet_collision" else "order"
        comp_iid, leg_iid, leg2_iid = _seed_caller_fixture(
            db, legacy_stale=legacy_stale, legacy_kind=legacy_kind
        )

        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)
        expected = {k: dict(v) for k, v in before.items()}
        expected[leg2_iid].update(status="manual_review", updated_at=NOW)
        if legacy_stale:
            expected[leg_iid].update(status="manual_review", updated_at=NOW)

        log = TelegramLog()
        call = FakeCallbackQuery(log, FakeUser(USER_LEG), f"check_c2c:{leg_iid}", FakeMessage(log, USER_LEG))

        async def invoke():
            router = handlers_user.create_user_router(db, is_main_bot=True)
            registered = [
                h for h in router.callback_query.handlers if h.callback.__name__ == "cb_check_card_auto"
            ]
            assert len(registered) == 1
            ok, _ = await registered[0].check(call)
            assert ok
            await registered[0].callback(call)

        with caplog.at_level(logging.WARNING):
            asyncio.run(invoke())

        assert _invoices(db) == expected, (
            "cb_check_card_auto permitted legacy call must preserve other owner's stale composite invoice byte-for-byte"
        )
        assert _non_invoice_dump(db) == before_non_inv
        assert len(log.events) == 1 and log.events[0].kind == "callback_answer"
        assert log.events[0].show_alert is True
        assert log.events[0].text == (REVIEW if legacy_stale else PENDING)
        assert any("composite" in r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING")
        assert SECRET_CARD not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("mode", ["miniapp_status_legacy_stale", "miniapp_status_legacy_fresh"])
def test_api_card_auto_invoice_status_legacy_preserves_other_owners_stale_composite(
    mini, tmp_path, monkeypatch, caplog, mode
):
    monkeypatch.setattr(database, "datetime", Clock)
    mini.main.close()
    _migrate_main_db(tmp_path, tmp_path / "main.db")
    db = database.Database(str(tmp_path / "main.db"))
    monkeypatch.setattr(mini.server, "main_db", db)
    try:
        for uid in (USER_LEG, USER_LEG2, USER_COMP):
            db.add_or_update_user(uid, f"u{uid}", "U")
        legacy_stale = mode == "miniapp_status_legacy_stale"
        comp_iid, leg_iid, leg2_iid = _seed_caller_fixture(db, legacy_stale=legacy_stale)

        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)
        expected = {k: dict(v) for k, v in before.items()}
        expected[leg2_iid].update(status="manual_review", updated_at=NOW)
        if legacy_stale:
            expected[leg_iid].update(status="manual_review", updated_at=NOW)

        headers = {"X-Init-Data": _init_data(MAIN_TOKEN, USER_LEG)}

        async def invoke():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mini.server.app, raise_app_exceptions=False),
                base_url="http://miniapp.test",
            ) as client:
                return await client.get(f"/api/card-auto-invoice/{leg_iid}/status", headers=headers)

        with caplog.at_level(logging.WARNING):
            resp = asyncio.run(invoke())

        assert resp.status_code == 200
        assert resp.json() == {
            "status": "manual_review" if legacy_stale else "pending",
            "amount_toman": 1023,
        }
        assert _invoices(db) == expected, (
            "api_card_auto_invoice_status permitted legacy call must preserve other owner's stale composite invoice byte-for-byte"
        )
        assert any("composite" in r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING")
        assert SECRET_CARD not in resp.text + caplog.text
        # Normalize only the authorized user upsert sequence bump and verify every other non-invoice row stays exact.
        seq_lines = [x for x in before_non_inv if "INSERT INTO \"sqlite_sequence\" VALUES('users'," in x]
        seq_val = int(re.search(r"VALUES\('users',(\d+)\)", seq_lines[0]).group(1))
        with db._get_conn() as conn:
            conn.execute("UPDATE sqlite_sequence SET seq=? WHERE name='users'", (seq_val,))
        assert _non_invoice_dump(db) == before_non_inv
    finally:
        db.close()


@pytest.mark.parametrize("mode", ["direct_match_legacy", "direct_match_unmatched"])
def test_match_and_complete_preserves_other_owners_stale_composite(
    tmp_path, monkeypatch, caplog, mode
):
    db = _open_db(tmp_path, monkeypatch, migrated=True)
    try:
        comp_iid, leg_iid, leg2_iid = _seed_caller_fixture(db, legacy_stale=False)
        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)
        expected = {k: dict(v) for k, v in before.items()}
        expected[leg2_iid].update(status="manual_review", updated_at=NOW)

        amount = 1023 if mode == "direct_match_legacy" else 99999
        if mode == "direct_match_legacy":
            expected[leg_iid].update(
                status="completed",
                matched_sender="bank-sms",
                matched_body="deposit 10230 rial",
                matched_device_id="dev-1",
                updated_at=NOW,
            )

        with caplog.at_level(logging.WARNING):
            matched = card_to_card_payment.match_and_complete(
                db, amount, sender="bank-sms", body="deposit 10230 rial", device_id="dev-1"
            )

        if mode == "direct_match_legacy":
            assert matched is not None and matched["id"] == leg_iid and matched["status"] == "completed"
        else:
            assert matched is None

        assert _invoices(db) == expected, (
            "match_and_complete must preserve other owner's stale composite invoice byte-for-byte"
        )
        assert _non_invoice_dump(db) == before_non_inv
        assert any("composite" in r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING")
        assert SECRET_CARD not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("mode", ["webhook_sms_matched_legacy", "webhook_sms_unmatched"])
def test_api_sms_forwarder_webhook_preserves_other_owners_stale_composite(
    mini, tmp_path, monkeypatch, caplog, mode
):
    monkeypatch.setattr(database, "datetime", Clock)
    mini.main.close()
    _migrate_main_db(tmp_path, tmp_path / "main.db")
    db = database.Database(str(tmp_path / "main.db"))
    monkeypatch.setattr(mini.server, "main_db", db)
    try:
        for uid in (USER_LEG, USER_LEG2, USER_COMP):
            db.add_or_update_user(uid, f"u{uid}", "U")
        db.set_setting("card_to_card_sms_webhook_token", SECRET_TOKEN)
        db.set_setting("card_to_card_sms_amount_unit", "rial")

        comp_iid, leg_iid, leg2_iid = _seed_caller_fixture(db, legacy_stale=False)
        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)
        expected = {k: dict(v) for k, v in before.items()}
        expected[leg2_iid].update(status="manual_review", updated_at=NOW)

        handoffs = []

        async def fake_handoff(d, tenant, row):
            handoffs.append((d.db_path, tenant.tenant_id, dict(row)))

        monkeypatch.setattr(mini.server, "_complete_generic_gateway_payment", fake_handoff)

        if mode == "webhook_sms_matched_legacy":
            body = {
                "matched_amount": "۱۰٬۲۳۰",
                "sender": "bank-sms",
                "body": "deposit 10230 rial",
                "device_id": "dev-1",
            }
            expected[leg_iid].update(
                status="completed",
                matched_sender="bank-sms",
                matched_body="deposit 10230 rial",
                matched_device_id="dev-1",
                updated_at=NOW,
            )
        else:
            body = {
                "matched_amount": "۹۹۹٬۹۹۰",
                "sender": "bank-sms",
                "body": "unmatched sms",
                "device_id": "dev-1",
            }

        async def invoke():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mini.server.app, raise_app_exceptions=False),
                base_url="http://miniapp.test",
            ) as client:
                return await client.post(
                    "/api/webhooks/sms-forwarder",
                    json=body,
                    headers={"X-Webhook-Token": SECRET_TOKEN},
                )

        with caplog.at_level(logging.WARNING):
            resp = asyncio.run(invoke())

        assert resp.status_code == 200
        logs = [dict(r) for r in db.get_recent_webhook_logs()]
        assert len(logs) == 1 and logs[0]["gateway"] == "card_to_card_sms" and logs[0]["verified"] == 1
        if mode == "webhook_sms_matched_legacy":
            assert resp.json() == {"status": "ok"}
            assert logs[0]["status"] == "matched" and logs[0]["txn_id"] == str(leg_iid)
            assert len(handoffs) == 1 and handoffs[0][2]["id"] == leg_iid
        else:
            assert resp.json() == {"status": "ignored"}
            assert logs[0]["status"] == "no_match"
            assert handoffs == []

        assert _invoices(db) == expected, (
            "api_sms_forwarder_webhook (matched or unmatched) must preserve other owner's stale composite invoice byte-for-byte"
        )
        assert any("composite" in r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING")
        for secret in (SECRET_CARD, SECRET_TOKEN):
            assert secret not in resp.text + caplog.text

        with db._get_conn() as conn:
            conn.execute("DELETE FROM payment_webhook_logs")
            conn.execute("DELETE FROM sqlite_sequence WHERE name='payment_webhook_logs'")
        assert _non_invoice_dump(db) == before_non_inv
    finally:
        db.close()
