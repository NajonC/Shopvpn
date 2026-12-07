"""T052-P02 (sensitive money/payment/TOCTOU): Finding 3 card-to-card expiry & secondary-item write protection.

Exercises ``database.py:expire_stale_card_to_card_invoices`` (and ``purge_old_card_to_card_invoices``)
directly and through:
- ordinary Telegram card status (``handlers_user.py:cb_check_card_auto``)
- SMS matching (``card_to_card_payment.py:match_and_complete``), both matched and unmatched SMS

on real migrated v1 and pre-migration SQLite schemas (zero DB row-reader monkeypatching), verifying:
1. Eligible ordinary invoices move to ``manual_review`` with ``updated_at == NOW``.
2. Another owner's pending invoice referencing a ``fixed_product`` reseller request whose ONLY composite
   item is a secondary entry in compact ``[[RESSELLER_SUPPLY_ITEMS:[...]]]`` preserves its ``status``
   and ``updated_at`` byte-for-byte — BOTH when already stale AND when a protected sibling becomes
   eligible between candidate selection and the ``UPDATE`` statement (TOCTOU via external connection
   and same-connection interleave).
3. Non-composite controls (all-legacy multi-item, ``volume_credit`` non-fixed with composite secondary
   item, ``wallet_topup`` numeric collision, pre-migration schema) still expire normally without spurious
   composite warnings, and no card/URL/secret data appears in logs.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from datetime import datetime
import json
import logging
from pathlib import Path
import sqlite3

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
from composite import migrations
import database
import handlers_user
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_card_status_guards import PENDING, REVIEW

OWNER = 9001
USER_LEG = 5101
USER_LEG2 = 5102
USER_COMP = 5201

SECRET_CARD = "6037-9975-SECRET-F3-CARD"
SECRET_PROD = "SECRET-F3-SECONDARY-COMP"


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 5, 12, 0, 0)


NOW = Clock.utcnow().isoformat()
PAST = "2026-12-05T11:59:59"
OLD_PURGE = "2026-11-01T00:00:00"
FUTURE = "2026-12-05T12:00:01"
OLD_UPDATED = "2026-11-01T00:00:00"


def _open_db(tmp_path: Path, monkeypatch, *, migrated: bool = True) -> tuple[database.Database, Path]:
    monkeypatch.setattr(database, "datetime", Clock)
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    db.close()

    if migrated:
        pre = tmp_path / "pre_upgrade"
        pre.mkdir()
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre,
                base_dir=tmp_path,
            ),
            expected_release="001-composite-subscriptions-t052-p02",
        )

    db = database.Database(str(db_path))
    for uid in (USER_LEG, USER_LEG2, USER_COMP):
        db.add_or_update_user(uid, f"u{uid}", "U")
    return db, db_path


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
    updated_at: str | None = OLD_UPDATED,
    created_at: str | None = None,
) -> int:
    iid = db.create_card_to_card_invoice(
        card_id, kind, ref_id, user_id, amount_toman - 10, amount_toman, expires_at
    )
    with db._get_conn() as conn:
        if created_at is not None:
            conn.execute(
                "UPDATE card_to_card_invoices SET status=?, updated_at=?, created_at=? WHERE id=?",
                (status, updated_at, created_at, iid),
            )
        else:
            conn.execute(
                "UPDATE card_to_card_invoices SET status=?, updated_at=? WHERE id=?",
                (status, updated_at, iid),
            )
    return iid


def _compact_items_text(note: str, items: list[dict[str, int]]) -> str:
    return f"{note} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"


def _seed_finding3_fixture(
    db: database.Database,
    *,
    migrated: bool = True,
    secondary_mode: str = "secondary_composite",
    leg_stale: bool = False,
):
    card = db.create_card_to_card_card(SECRET_CARD, "Holder", "Bank")
    cat = db.add_category("Supply F3")
    prod_leg = db.add_product(cat, "Primary Legacy F3", 10_000)
    prod_sec = db.add_product(cat, SECRET_PROD, 12_000)
    prod_unrel = db.add_product(cat, "Unrelated Comp F3", 15_000)
    if migrated:
        with db._get_conn() as conn:
            if secondary_mode in {"secondary_composite", "nonfixed_secondary", "wallet_collision"}:
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (prod_sec,))
            elif secondary_mode == "multi_legacy":
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (prod_unrel,))

    items = [{"product_id": prod_leg, "quantity": 2}, {"product_id": prod_sec, "quantity": 4}]
    supply_model = "volume_credit" if secondary_mode == "nonfixed_secondary" else "fixed_product"
    req_id = db.create_reseller_request(
        USER_COMP,
        10 if supply_model == "volume_credit" else 0,
        _compact_items_text("F3 multi-item supply", items),
        supply_model=supply_model,
        supply_product_id=prod_leg,
        supply_qty=2,
        bot_choice="none",
    )

    leg_oid = db.create_order(USER_LEG, prod_leg, 10_000)
    leg2_oid = db.create_order(USER_LEG2, prod_leg, 10_000)

    # Disjoint invoice IDs from order / reseller_request IDs.
    with db._get_conn() as conn:
        conn.execute(
            "INSERT INTO card_to_card_invoices "
            "(id, card_id, kind, ref_id, user_id, base_amount_toman, amount_toman, status, expires_at, updated_at) "
            "VALUES (300, ?, 'wallet_topup', 77777, ?, 500, 501, 'completed', ?, ?)",
            (card, USER_LEG2, PAST, OLD_UPDATED),
        )

    target_kind = "wallet_topup" if secondary_mode == "wallet_collision" else "reseller_request"
    static_target_iid = _add_invoice(
        db,
        card,
        kind=target_kind,
        ref_id=req_id,
        user_id=USER_COMP,
        amount_toman=2045,
        expires_at=PAST,
        status="pending",
        updated_at=OLD_UPDATED,
    )
    late_target_iid = _add_invoice(
        db,
        card,
        kind=target_kind,
        ref_id=req_id,
        user_id=USER_COMP,
        amount_toman=2089,
        expires_at=FUTURE,
        status="pending",
        updated_at=OLD_UPDATED,
    )
    ord_stale_iid = _add_invoice(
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
    ord_caller_iid = _add_invoice(
        db,
        card,
        kind="order",
        ref_id=leg_oid,
        user_id=USER_LEG,
        amount_toman=1023,
        expires_at=PAST if leg_stale else FUTURE,
        status="pending",
        updated_at=None,
    )
    return {
        "card": card,
        "req_id": req_id,
        "static_target": static_target_iid,
        "late_target": late_target_iid,
        "ord_stale": ord_stale_iid,
        "ord_caller": ord_caller_iid,
    }


def _install_toctou_hook(
    db: database.Database,
    db_path: Path,
    monkeypatch,
    late_iid: int,
    *,
    interleave: str,
) -> dict[str, bool]:
    """Flip ``late_iid.expires_at`` to ``PAST`` between candidate SELECT and UPDATE."""
    state = {"done": False, "locked": False, "saw_select": False}
    real_get_conn = db._get_conn

    def _flip_external():
        if state["done"] or state["locked"]:
            return
        conn2 = sqlite3.connect(str(db_path), timeout=0.05)
        try:
            conn2.execute(
                "UPDATE card_to_card_invoices SET expires_at=? WHERE id=?",
                (PAST, late_iid),
            )
            conn2.commit()
            state["done"] = True
        except sqlite3.OperationalError:
            state["locked"] = True
        finally:
            conn2.close()

    class _CursorProxy:
        def __init__(self, inner_conn, cursor):
            self._inner_conn = inner_conn
            self._cursor = cursor

        def fetchall(self):
            rows = self._cursor.fetchall()
            if not state["done"] and not state["locked"]:
                if interleave == "same_conn":
                    # Mutate strictly AFTER candidate SELECT enumeration finishes and BEFORE UPDATE runs.
                    self._inner_conn.execute(
                        "UPDATE card_to_card_invoices SET expires_at=? WHERE id=?",
                        (PAST, late_iid),
                    )
                    state["done"] = True
                elif interleave == "external_conn":
                    _flip_external()
            return rows

        def __getattr__(self, attr):
            return getattr(self._cursor, attr)

    class _ConnProxy:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, sql, *a, **kw):
            res = self._inner.execute(sql, *a, **kw)
            if (
                not state["done"]
                and not state["locked"]
                and "FROM card_to_card_invoices" in sql
                and "expires_at" in sql
                and sql.lstrip().upper().startswith("SELECT")
            ):
                state["saw_select"] = True
                return _CursorProxy(self._inner, res)
            return res

        def __getattr__(self, attr):
            return getattr(self._inner, attr)

    @contextmanager
    def _hooked_get_conn():
        with real_get_conn() as inner:
            yield _ConnProxy(inner)
        if interleave == "external_conn" and state["saw_select"] and not state["done"] and not state["locked"]:
            _flip_external()

    monkeypatch.setattr(db, "_get_conn", _hooked_get_conn)
    return state


@pytest.mark.parametrize("interleave", ["same_conn", "external_conn"])
@pytest.mark.parametrize(
    "trigger",
    [
        "direct_sql",
        "tg_card_status_stale",
        "tg_card_status_fresh",
        "sms_matched",
        "sms_unmatched",
    ],
)
def test_finding3_secondary_composite_and_toctou_across_triggers(
    tmp_path, monkeypatch, caplog, interleave, trigger
):
    db, db_path = _open_db(tmp_path, monkeypatch, migrated=True)
    try:
        leg_stale = trigger == "tg_card_status_stale"
        ids = _seed_finding3_fixture(
            db, migrated=True, secondary_mode="secondary_composite", leg_stale=leg_stale
        )
        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)

        hook_state = _install_toctou_hook(
            db, db_path, monkeypatch, ids["late_target"], interleave=interleave
        )

        with caplog.at_level(logging.WARNING):
            if trigger == "direct_sql":
                assert db.expire_stale_card_to_card_invoices() is None
            elif trigger in {"tg_card_status_stale", "tg_card_status_fresh"}:
                log = TelegramLog()
                call = FakeCallbackQuery(
                    log,
                    FakeUser(USER_LEG),
                    f"check_c2c:{ids['ord_caller']}",
                    FakeMessage(log, USER_LEG),
                )

                async def _invoke_tg():
                    router = handlers_user.create_user_router(db, is_main_bot=True)
                    registered = [
                        h for h in router.callback_query.handlers if h.callback.__name__ == "cb_check_card_auto"
                    ]
                    assert len(registered) == 1
                    ok, _ = await registered[0].check(call)
                    assert ok
                    await registered[0].callback(call)

                asyncio.run(_invoke_tg())
                assert len(log.events) == 1 and log.events[0].kind == "callback_answer"
                assert log.events[0].show_alert is True
                assert log.events[0].text == (REVIEW if leg_stale else PENDING)
            elif trigger == "sms_matched":
                matched = card_to_card_payment.match_and_complete(
                    db, 1023, sender="bank-sms", body="deposit 10230 rial", device_id="dev-f3"
                )
                assert matched is not None and matched["id"] == ids["ord_caller"] and matched["status"] == "completed"
            else:
                matched = card_to_card_payment.match_and_complete(
                    db, 99999, sender="bank-sms", body="unmatched sms", device_id="dev-f3"
                )
                assert matched is None

        expected = {k: dict(v) for k, v in before.items()}
        expected[ids["ord_stale"]].update(status="manual_review", updated_at=NOW)
        if trigger == "tg_card_status_stale":
            expected[ids["ord_caller"]].update(status="manual_review", updated_at=NOW)
        elif trigger == "sms_matched":
            expected[ids["ord_caller"]].update(
                status="completed",
                matched_sender="bank-sms",
                matched_body="deposit 10230 rial",
                matched_device_id="dev-f3",
                updated_at=NOW,
            )
        if hook_state["done"]:
            # If the interleave actually rewrote expires_at before UPDATE, status & updated_at MUST stay intact!
            expected[ids["late_target"]]["expires_at"] = PAST

        assert _invoices(db) == expected, (
            "Finding 3: ordinary invoice moves to manual_review while secondary-composite & late-TOCTOU invoices "
            "preserve status and updated_at"
        )
        if interleave == "same_conn":
            assert hook_state["done"] is True, "same_conn TOCTOU hook must execute between SELECT and UPDATE"
        else:
            assert hook_state["locked"] is True or hook_state["done"] is True, (
                "external_conn TOCTOU hook must either observe BEGIN IMMEDIATE lock or execute"
            )
        assert _non_invoice_dump(db) == before_non_inv
        warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        assert any("composite_unsupported" in m for m in warnings)
        for secret in (SECRET_CARD, SECRET_PROD):
            assert secret not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "mode",
    ["multi_legacy", "nonfixed_secondary", "wallet_collision", "premigration"],
)
def test_finding3_allowed_controls_expire_without_composite_warning(tmp_path, monkeypatch, caplog, mode):
    migrated = mode != "premigration"
    db, _ = _open_db(tmp_path, monkeypatch, migrated=migrated)
    try:
        ids = _seed_finding3_fixture(
            db,
            migrated=migrated,
            secondary_mode="secondary_composite" if mode == "premigration" else mode,
            leg_stale=False,
        )
        before = _invoices(db)
        before_non_inv = _non_invoice_dump(db)
        expected = {k: dict(v) for k, v in before.items()}
        expected[ids["ord_stale"]].update(status="manual_review", updated_at=NOW)
        expected[ids["static_target"]].update(status="manual_review", updated_at=NOW)

        with caplog.at_level(logging.WARNING):
            assert db.expire_stale_card_to_card_invoices() is None

        assert _invoices(db) == expected
        assert _non_invoice_dump(db) == before_non_inv
        warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        assert not any("composite" in m for m in warnings)
    finally:
        db.close()


def test_purge_old_card_to_card_invoices_protects_secondary_composite(tmp_path, monkeypatch, caplog):
    db, _ = _open_db(tmp_path, monkeypatch, migrated=True)
    try:
        ids = _seed_finding3_fixture(db, migrated=True, secondary_mode="secondary_composite")
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE card_to_card_invoices SET status='manual_review', created_at=?, updated_at=? WHERE id IN (?, ?)",
                (OLD_PURGE, OLD_PURGE, ids["static_target"], ids["ord_stale"]),
            )
            conn.execute(
                "UPDATE card_to_card_invoices SET created_at=?, updated_at=? WHERE id=300",
                (NOW, NOW),
            )
        before = _invoices(db)
        expected = {k: dict(v) for k, v in before.items() if k != ids["ord_stale"]}

        with caplog.at_level(logging.WARNING):
            assert db.purge_old_card_to_card_invoices(days=7) is None

        assert _invoices(db) == expected
        warnings = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        assert any("composite_unsupported" in m for m in warnings)
        assert SECRET_CARD not in caplog.text and SECRET_PROD not in caplog.text
    finally:
        db.close()
