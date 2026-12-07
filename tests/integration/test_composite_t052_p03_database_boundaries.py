"""T052-P03 orchestrator-owned regression tests: remaining database.py composite boundaries.

Covers:
1. get_latest_pending_order_awaiting_receipt: Finding 1/2 originating-purchase (custom
   order_id, bank configs.order_id, and bank configs.order_id IS NULL reverse
   orders.config_id), product/custom-product composite refusal, Finding 5 cross-owner
   permission, pre-migration compatibility, and zero DB-getter call side effects.
2. expire_stale_extra_invoices & purge_old_extra_invoices: atomic BEGIN IMMEDIATE +
   allowlist-bounded TOCTOU protection (same-conn post-fetchall interleave and external
   connection interleave) for both order-linked and compact multi-item reseller-request
   extra invoices, plus sanitized diagnostic gating (warning iff skipping).
3. cancel_and_delete_extra_invoice: Finding 1/2 reverse-linked bank renewal composite
   refusal vs cross-owner legacy allowance.
4. approve_reseller_request_payment & complete_reseller_request_gateway_payment:
   pre-migration allowance, non-fixed (volume_credit) allowance even with composite
   product IDs, and refusal on ineligible-status composite fixed_product requests.
5. count_available_configs & check_low_stock_alert_state: pre-setting refusal for
   composite auto products and pre-reset refusal for latched composite products.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import json
import logging
from pathlib import Path
import sqlite3

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

from composite import migrations
import database
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 6101
OTHER = 6102

SECRET_REMOTE = "p03-secret-remote-id"
SECRET_ORDER_NUM = "p03-secret-order-num"
SECRET_URL = "https://pay.example.invalid/p03-secret-token"
SECRET_REQ_NOTE = "p03-secret-reseller-note"


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 7, 12, 0, 0)


NOW = Clock.utcnow().isoformat()
OLD = "2026-11-01T00:00:00"
OLD_SPACE = "2026-11-01 00:00:00"
FUTURE = "2027-01-01T00:00:00"
FUTURE_SPACE = "2027-01-01 00:00:00"


def _init_db(tmp_path: Path, *, migrated: bool, add_ccp_kind: bool = False) -> tuple[database.Database, Path]:
    db_path = tmp_path / ("migrated.db" if migrated else "premigration.db")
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
            expected_release="001-composite-subscriptions-t052-p03",
        )
        db = database.Database(str(db_path))
        if add_ccp_kind:
            with db._get_conn() as conn:
                conn.execute("ALTER TABLE custom_config_products ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
    db.add_or_update_user(BUYER, "buyer6101", "Buyer")
    db.add_or_update_user(OTHER, "other6102", "Other")
    return db, db_path


def _extra_rows(db: database.Database) -> dict[int, dict]:
    with db._get_conn() as conn:
        return {
            r["id"]: dict(r)
            for r in conn.execute("SELECT * FROM extra_gateway_invoices ORDER BY id").fetchall()
        }


def _non_extra(state: list[str]) -> list[str]:
    return [
        line
        for line in state
        if not line.startswith('INSERT INTO "extra_gateway_invoices"')
        and not line.startswith("INSERT INTO \"sqlite_sequence\" VALUES('extra_gateway_invoices'")
    ]


def _seed_extra_invoice(
    db: database.Database,
    *,
    kind: str,
    ref_id: int,
    user_id: int,
    status: str,
    created: str,
    updated: str,
    suffix: str,
    gateway: str = "zarinpal",
) -> int:
    iid = db.create_extra_invoice(
        gateway,
        kind,
        ref_id,
        user_id,
        1200,
        1200,
        remote_id=f"{SECRET_REMOTE}-{suffix}",
        order_number=f"{SECRET_ORDER_NUM}-{suffix}",
        payment_url=f"{SECRET_URL}/{suffix}",
        meta={"tag": suffix},
    )
    with db._get_conn() as conn:
        conn.execute(
            "UPDATE extra_gateway_invoices SET status=?, created_at=?, updated_at=? WHERE id=?",
            (status, created, updated, iid),
        )
    return iid


# ---------------------------------------------------------------------------
# 1. get_latest_pending_order_awaiting_receipt: Finding 1/2 & Finding 5
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "scenario,expected_blocked",
    [
        ("product_composite", True),
        ("custom_product_composite", True),
        ("renewal_custom_origin_same_owner", True),
        ("renewal_bank_forward_origin_same_owner", True),
        ("renewal_bank_reverse_origin_null_order_id", True),
        ("renewal_custom_origin_other_owner", False),
        ("renewal_bank_reverse_origin_other_owner", False),
        ("premigration_ordinary", False),
    ],
)
def test_pending_receipt_order_origin_and_product_classification(
    tmp_path, monkeypatch, scenario, expected_blocked
):
    migrated = scenario != "premigration_ordinary"
    db, _ = _init_db(
        tmp_path,
        migrated=migrated,
        add_ccp_kind=(scenario == "custom_product_composite"),
    )
    try:
        cat = db.add_category("Pending Receipt Cat")
        prod_leg = db.add_product(cat, "Legacy Product", 1000)
        prod_comp = db.add_product(cat, "Composite Product", 2000)
        sid = db.add_panel_server("Panel P03", "3xui", "https://panel.example.invalid", "u", "p")
        ccp_leg = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=100)
        ccp_comp = db.create_custom_config_product("Composite CCP", sid, flat_price_per_gb=100)
        if migrated:
            with db._get_conn() as conn:
                conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (prod_leg,))
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (prod_comp,))
                if scenario == "custom_product_composite":
                    conn.execute("UPDATE custom_config_products SET service_kind='legacy' WHERE id=?", (ccp_leg,))
                    conn.execute("UPDATE custom_config_products SET service_kind='composite' WHERE id=?", (ccp_comp,))

        # Older ordinary pending order must not be silently selected when the latest pending order is composite.
        older_oid = db.create_order(BUYER, prod_leg, 1000)
        assert older_oid > 0

        if scenario == "product_composite":
            latest_oid = db.create_order(BUYER, prod_comp, 2000)
        elif scenario == "custom_product_composite":
            latest_oid = db.create_custom_config_order(
                BUYER, 10, "p03_custom", sid, 1500, custom_product_id=ccp_comp, custom_duration_days=30
            )
        elif scenario in ("renewal_custom_origin_same_owner", "renewal_custom_origin_other_owner"):
            origin_owner = BUYER if scenario == "renewal_custom_origin_same_owner" else OTHER
            orig_oid = db.create_order(origin_owner, prod_leg, 1000)
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (orig_oid,))
            cc_id = db.add_custom_config(
                BUYER, sid, "p03_cc", 10, 30, "https://sub.example.invalid/p03",
                order_id=orig_oid, product_id=ccp_leg,
            )
            latest_oid = db.create_renewal_order(BUYER, "custom", cc_id, "full", 10, 30, 1200)
        elif scenario == "renewal_bank_forward_origin_same_owner":
            orig_oid = db.create_order(BUYER, prod_leg, 1000)
            db.add_configs(prod_leg, ["vless://p03-bank-fwd"])
            with db._get_conn() as conn:
                cfg_id = conn.execute("SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1", (prod_leg,)).fetchone()["id"]
                conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (orig_oid,))
                conn.execute(
                    "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=? WHERE id=?",
                    (BUYER, orig_oid, cfg_id),
                )
            latest_oid = db.create_renewal_order(BUYER, "config", cfg_id, "full", 0, 30, 1200)
        elif scenario in ("renewal_bank_reverse_origin_null_order_id", "renewal_bank_reverse_origin_other_owner"):
            origin_owner = BUYER if scenario == "renewal_bank_reverse_origin_null_order_id" else OTHER
            orig_oid = db.create_order(origin_owner, prod_leg, 1000)
            db.add_configs(prod_leg, ["vless://p03-bank-rev"])
            with db._get_conn() as conn:
                cfg_id = conn.execute("SELECT id FROM configs WHERE product_id=? ORDER BY id DESC LIMIT 1", (prod_leg,)).fetchone()["id"]
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='composite', config_id=? WHERE id=?",
                    (cfg_id, orig_oid),
                )
                conn.execute(
                    "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=NULL WHERE id=?",
                    (BUYER, cfg_id),
                )
            latest_oid = db.create_renewal_order(BUYER, "config", cfg_id, "full", 0, 30, 1200)
        else:
            latest_oid = db.create_order(BUYER, prod_leg, 1000)

        # Ensure calling get_latest_pending_order_awaiting_receipt does NOT invoke db.get_order/db.get_product
        # (preserving exact call traces in handlers_user fallback tests).
        getter_calls = []
        for gname in ("get_order", "get_product"):
            orig = getattr(db, gname)

            def _track(*a, _g=gname, _o=orig, **kw):
                getter_calls.append(_g)
                return _o(*a, **kw)

            monkeypatch.setattr(db, gname, _track)

        before = dump(db)
        if expected_blocked:
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                db.get_latest_pending_order_awaiting_receipt(BUYER)
        else:
            got = db.get_latest_pending_order_awaiting_receipt(BUYER)
            assert got is not None and type(got) is sqlite3.Row and got["id"] == latest_oid
        assert dump(db) == before
        assert getter_calls == []
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. Extra-gateway bulk expire/purge atomic TOCTOU & diagnostics
# ---------------------------------------------------------------------------


def _install_extra_toctou_hook(
    monkeypatch,
    db: database.Database,
    db_path: Path,
    late_iid: int,
    *,
    op: str,
    mode: str,
    injected: dict[str, bool],
):
    real_get_conn = db._get_conn

    def _make_late_eligible_same_conn(inner_conn):
        inner_conn.execute(
            "UPDATE extra_gateway_invoices SET created_at=?, updated_at=? WHERE id=?",
            (OLD_SPACE, OLD, late_iid),
        )
        injected["done"] = True

    def _make_late_eligible_external():
        conn2 = sqlite3.connect(str(db_path), timeout=0.05)
        try:
            conn2.execute(
                "UPDATE extra_gateway_invoices SET created_at=?, updated_at=? WHERE id=?",
                (OLD_SPACE, OLD, late_iid),
            )
            conn2.commit()
            injected["done"] = True
        except sqlite3.OperationalError:
            injected["locked"] = True
        finally:
            conn2.close()

    class _CursorProxy:
        def __init__(self, inner_cur, inner_conn, trigger: bool):
            self._inner_cur = inner_cur
            self._inner_conn = inner_conn
            self._trigger = trigger

        def fetchall(self):
            rows = self._inner_cur.fetchall()
            if self._trigger and not injected["done"] and not injected["locked"]:
                assert all(r["id"] != late_iid for r in rows), (
                    "late_iid must become eligible strictly after candidate enumeration"
                )
                if mode == "same_conn":
                    _make_late_eligible_same_conn(self._inner_conn)
                else:
                    _make_late_eligible_external()
            return rows

        def __getattr__(self, attr):
            return getattr(self._inner_cur, attr)

    class _ConnProxy:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, sql, *a, **kw):
            cur = self._inner.execute(sql, *a, **kw)
            params = a[0] if a else ()
            is_select = (
                "FROM extra_gateway_invoices" in sql
                and sql.lstrip().upper().startswith("SELECT")
                and (op == "purge" or (isinstance(params, (tuple, list)) and "zarinpal" in params))
            )
            return _CursorProxy(cur, self._inner, trigger=is_select)

        def __getattr__(self, attr):
            return getattr(self._inner, attr)

    @contextmanager
    def hooked_get_conn():
        with real_get_conn() as inner:
            yield _ConnProxy(inner)

    monkeypatch.setattr(db, "_get_conn", hooked_get_conn)


@pytest.mark.parametrize("op", ["expire", "purge"])
@pytest.mark.parametrize("link_kind", ["order", "multiitem_reseller"])
@pytest.mark.parametrize("interleave", ["same_conn", "external_conn"])
def test_extra_gateway_bulk_toctou_atomic_allowlist(
    tmp_path, monkeypatch, caplog, op, link_kind, interleave
):
    monkeypatch.setattr(database, "datetime", Clock)
    db, db_path = _init_db(tmp_path, migrated=True)
    try:
        cat = db.add_category("Extra TOCTOU")
        p_leg = db.add_product(cat, "Leg Extra", 1000)
        p_comp = db.add_product(cat, "Comp Extra", 2000)
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (p_leg,))
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p_comp,))

        oid_leg = db.create_order(OTHER, p_leg, 1000)
        oid_comp = db.create_order(BUYER, p_comp, 2000)
        if link_kind == "order":
            prot_kind, prot_ref = "order", oid_comp
        else:
            items = [{"product_id": p_leg, "quantity": 1}, {"product_id": p_comp, "quantity": 2}]
            rid = db.create_reseller_request(
                BUYER,
                0,
                f"{SECRET_REQ_NOTE} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]",
                supply_model="fixed_product",
                supply_product_id=p_leg,
                supply_qty=1,
                bot_choice="none",
            )
            prot_kind, prot_ref = "reseller_request", rid

        init_status = "expired" if op == "purge" else "pending"
        ord_elig = _seed_extra_invoice(
            db, kind="order", ref_id=oid_leg, user_id=OTHER,
            status=init_status, created=OLD_SPACE, updated=OLD, suffix="ord-elig",
        )
        ord_keep = _seed_extra_invoice(
            db, kind="order", ref_id=oid_leg, user_id=OTHER,
            status="completed" if op == "expire" else init_status,
            created=FUTURE_SPACE, updated=FUTURE, suffix="ord-keep",
        )
        static_comp = _seed_extra_invoice(
            db, kind=prot_kind, ref_id=prot_ref, user_id=BUYER,
            status=init_status, created=OLD_SPACE, updated=OLD, suffix="comp-static",
        )
        late_comp = _seed_extra_invoice(
            db, kind=prot_kind, ref_id=prot_ref, user_id=BUYER,
            status=init_status, created=FUTURE_SPACE, updated=FUTURE, suffix="comp-late",
        )

        before_all = dump(db)
        before_rows = _extra_rows(db)
        injected = {"done": False, "locked": False}
        _install_extra_toctou_hook(
            monkeypatch, db, db_path, late_comp, op=op, mode=interleave, injected=injected
        )

        caplog.set_level(logging.WARNING)
        if op == "expire":
            db.expire_stale_extra_invoices()
        else:
            db.purge_old_extra_invoices(days=7)

        if interleave == "same_conn":
            assert injected["done"] is True
        else:
            assert injected["locked"] is True or injected["done"] is True

        after_rows = _extra_rows(db)
        assert _non_extra(dump(db)) == _non_extra(before_all)
        assert after_rows[ord_keep] == before_rows[ord_keep]
        if op == "expire":
            assert after_rows[ord_elig]["status"] == "expired"
            assert after_rows[ord_elig]["updated_at"] == NOW
        else:
            assert ord_elig not in after_rows

        assert after_rows[static_comp] == before_rows[static_comp]
        expected_late = dict(before_rows[late_comp])
        if injected["done"]:
            expected_late["created_at"] = OLD_SPACE
            expected_late["updated_at"] = OLD
        assert late_comp in after_rows and after_rows[late_comp] == expected_late
        assert "composite_unsupported" in caplog.text
        for secret in (SECRET_REMOTE, SECRET_ORDER_NUM, SECRET_URL, SECRET_REQ_NOTE):
            assert secret not in caplog.text
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. cancel_and_delete_extra_invoice: Finding 1/2 reverse-linked bank renewal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("same_owner", [True, False])
def test_cancel_extra_invoice_bank_reverse_origin(tmp_path, caplog, same_owner):
    db, _ = _init_db(tmp_path, migrated=True)
    try:
        cat = db.add_category("Bank Reverse Cat")
        p_leg = db.add_product(cat, "Legacy Bank", 1000)
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (p_leg,))
        db.add_configs(p_leg, ["vless://p03-extra-rev"])
        orig_owner = BUYER if same_owner else OTHER
        orig_oid = db.create_order(orig_owner, p_leg, 1000)
        with db._get_conn() as conn:
            cfg_id = conn.execute("SELECT id FROM configs WHERE product_id=? LIMIT 1", (p_leg,)).fetchone()["id"]
            conn.execute(
                "UPDATE orders SET status='approved', service_kind='composite', config_id=? WHERE id=?",
                (cfg_id, orig_oid),
            )
            conn.execute(
                "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=NULL WHERE id=?",
                (BUYER, cfg_id),
            )
        ren_oid = db.create_renewal_order(BUYER, "config", cfg_id, "full", 0, 30, 1000)
        iid = _seed_extra_invoice(
            db, kind="order", ref_id=ren_oid, user_id=BUYER,
            status="pending", created=OLD_SPACE, updated=OLD, suffix="rev-cancel",
        )
        before = dump(db)
        caplog.set_level(logging.WARNING)
        if same_owner:
            with pytest.raises(ValueError, match="(?i)composite"):
                db.cancel_and_delete_extra_invoice(iid)
            assert dump(db) == before
            assert "composite_unsupported" in caplog.text
            assert SECRET_REMOTE not in caplog.text and SECRET_URL not in caplog.text
        else:
            assert db.cancel_and_delete_extra_invoice(iid) is None
            assert db.get_extra_invoice(iid) is None
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. Reseller payment SQL: pre-migration, non-fixed allowance, ineligible composite
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("entry", ["approve_reseller_request_payment", "complete_reseller_request_gateway_payment"])
@pytest.mark.parametrize("mode", ["premigration", "nonfixed_volume_credit", "ineligible_composite_secondary"])
def test_reseller_payment_sql_premigration_nonfixed_and_ineligible(tmp_path, caplog, entry, mode):
    migrated = mode != "premigration"
    db, _ = _init_db(tmp_path, migrated=migrated)
    try:
        cat = db.add_category("Reseller P03")
        p_leg = db.add_product(cat, "Leg Supply", 1000)
        p_comp = db.add_product(cat, "Comp Supply", 2000)
        if migrated:
            with db._get_conn() as conn:
                conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (p_leg,))
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p_comp,))

        items = [{"product_id": p_leg, "quantity": 1}, {"product_id": p_comp, "quantity": 2}]
        req_text = f"{SECRET_REQ_NOTE} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"
        supply_model = "volume_credit" if mode == "nonfixed_volume_credit" else "fixed_product"
        supply_pid = p_comp if mode == "nonfixed_volume_credit" else p_leg
        rid = db.create_reseller_request(
            BUYER,
            10 if supply_model == "volume_credit" else 0,
            req_text,
            supply_model=supply_model,
            supply_product_id=supply_pid,
            supply_qty=1,
            tier_code="gold",
            bot_choice="none",
        )
        active_status = "awaiting_payment_review" if entry == "approve_reseller_request_payment" else "awaiting_payment"
        seed_status = "pending_review" if mode == "ineligible_composite_secondary" else active_status
        with db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET status=? WHERE id=?", (seed_status, rid))

        before = dump(db)
        caplog.set_level(logging.WARNING)
        fn = getattr(db, entry)
        args = (rid, OWNER) if entry == "approve_reseller_request_payment" else (rid,)
        if mode == "ineligible_composite_secondary":
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                fn(*args)
            assert dump(db) == before
            assert SECRET_REQ_NOTE not in caplog.text
        else:
            assert fn(*args) is True
            assert db.get_reseller_request(rid)["status"] == "awaiting_bot_info"
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 5. Stock database boundaries: composite refusal before settings/latch reset
# ---------------------------------------------------------------------------


def test_stock_database_composite_refuses_before_setting_read_and_latch_reset(tmp_path, monkeypatch):
    db, _ = _init_db(tmp_path, migrated=True)
    try:
        cat = db.add_category("Stock P03")
        p_comp = db.add_product(cat, "Composite Stock", 1000, is_auto_provision=1)
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE products SET service_kind='composite', low_stock_alert_sent=1 WHERE id=?",
                (p_comp,),
            )

        setting_calls = []
        orig_get_setting = db.get_setting

        def _track_setting(*a, **kw):
            setting_calls.append(a)
            return orig_get_setting(*a, **kw)

        monkeypatch.setattr(db, "get_setting", _track_setting)
        before = dump(db)

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            db.count_available_configs(p_comp)
        assert setting_calls == []
        assert dump(db) == before

        # High stock > threshold would reset low_stock_alert_sent from 1 -> 0 if unguarded!
        with pytest.raises(ValueError, match="^composite_unsupported$"):
            db.check_low_stock_alert_state(p_comp, stock=10, threshold=1)
        assert dump(db) == before
        assert db.get_product(p_comp)["low_stock_alert_sent"] == 1
    finally:
        db.close()
