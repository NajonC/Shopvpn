"""T050-CG-P11: Extra-gateway pre-migration schema & multi-item request_text guards (T050 / T052).

Closes Astra findings.tsv:84-102 and findings.tsv:153-171 across all 19 P27-P32 callers:
- database.py:5485 list_extra_invoices (all & gateway-filtered)
- database.py:5497 list_open_extra_invoices
- database.py:5505 expire_stale_extra_invoices
- database.py:5520 purge_old_extra_invoices
- database.py:5516 cancel_and_delete_extra_invoice
- extra_gateway_payment.py:141 create_invoice_for (new & pending reuse)
- extra_gateway_payment.py:359 ref_still_payable
- extra_gateway_payment.py:243 check_invoice (paid & cached completed)
- extra_gateway_payment.py:332 process_invoice
- extra_gateway_payment.py:371 process_stars_payment
- extra_gateway_user.py:69 stars_pre_checkout
- extra_gateway_user.py:87 stars_successful_payment
- extra_gateway_user.py:101 cb_check_extra_gateway
- extra_gateway_payment.py:392 poll_loop
- extra_gateway_admin.py:89 _load_invoices
- extra_gateway_admin.py:94 _show_invoices (including beyond page 50)
- extra_gateway_admin.py:236 cb_view_xgw_invoice
- extra_gateway_admin.py:296 cb_cancel_xgw_invoice
- extra_gateway_admin.py:274 cb_check_xgw_invoice

Verified on three real SQLite layouts without monkeypatching DB row readers:
1. Native pre-migration schema (db.init_db(OWNER) lacking products.service_kind,
   orders.service_kind, and reseller_requests.service_kind) — SC-012 compatibility.
2. Real composite.migrations.migrate v1 schema (products/orders.service_kind present,
   reseller_requests.service_kind absent) — compact producer multi-item request_text
   with legacy primary supply_product_id and composite secondary item.
3. Migrated v1 + optional reseller_requests.service_kind — separately marked composite
   request when all referenced products are legacy, plus explicit-legacy controls.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import inspect
import json
from pathlib import Path
import shutil
import sqlite3
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

from aiogram import Router
from composite import migrations
import database
import extra_gateway_admin as admin
import extra_gateway_payment as egp
import extra_gateway_registry
import extra_gateway_user as user
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 5001
OTHER_BUYER = 5002

MODES = (
    "premigration",
    "secondary_composite",
    "request_only_composite",
    "multi_legacy",
    "wallet_collision",
    "nonfixed_secondary",
)
BLOCKED_MODES = {"secondary_composite", "request_only_composite"}

TENANT = "p11-selected-tenant"
REMOTE = "p11-selected-remote"
URL = "https://pay.example.invalid/p11-selected"
META = {"retained": "p11-selected", "quantity": 4}
DELIVERY_TEXT = "p11 synthetic delivery"
CHARGE = "p11-telegram-charge-secret"
PROGRESS_USER = "در حال بررسی وضعیت پرداخت..."
PROGRESS_ADMIN = "در حال بررسی..."
CANCEL_ADMIN = "✅ فاکتور لغو و حذف شد."
STATUS_TEXT = {
    "pending": "🟠 در انتظار",
    "expired": "🔴 منقضی‌شده",
    "completed": "🟢 تکمیل‌شده",
}
KIND_TEXT = {
    "wallet_topup": "👛 شارژ کیف پول",
    "reseller_request": "🏪 هزینه نمایندگی",
}


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 3, 12, 0, 0)


def _table_cols(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _compact_request_text(note: str, items: list[dict[str, int]]) -> str:
    """Exact compact producer format from admin_panel/server.py:4687."""
    return f"{note} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"


def _non_invoice(state: list[str]) -> list[str]:
    return [
        line
        for line in state
        if not line.startswith('INSERT INTO "extra_gateway_invoices"')
        and not line.startswith("INSERT INTO \"sqlite_sequence\" VALUES('extra_gateway_invoices'")
    ]


def _rows(db: database.Database) -> dict[int, dict]:
    with db._get_conn() as conn:
        return {
            r["id"]: dict(r)
            for r in conn.execute("SELECT * FROM extra_gateway_invoices ORDER BY id").fetchall()
        }


def _add_invoice(
    c: SimpleNamespace,
    kind: str,
    ref_id: int,
    status: str = "pending",
    gateway: str = "zarinpal",
    created: str = "2026-12-01 00:00:00",
    updated: str | None = "2026-12-01T00:00:00",
) -> int:
    c.invoice_serial = getattr(c, "invoice_serial", 0) + 1
    ident = c.db.create_extra_invoice(
        gateway,
        kind,
        ref_id,
        BUYER,
        900,
        901,
        f"remote-{ref_id}",
        f"p11-req-{ref_id}-{c.invoice_serial}",
        f"https://pay.example.invalid/{ref_id}",
        {"retained": ref_id},
    )
    with c.db._get_conn() as conn:
        conn.execute(
            "UPDATE extra_gateway_invoices SET status=?, created_at=?, updated_at=? WHERE id=?",
            (status, created, updated, ident),
        )
    assert ident != ref_id
    return ident


def _call_no_schema_crash(fn, mode: str):
    try:
        return fn()
    except (sqlite3.OperationalError, KeyError) as exc:
        raise AssertionError(
            f"pre-migration schema compatibility failed ({mode}): {exc}"
        ) from exc


def _arun_no_schema_crash(coro_fn, mode: str):
    async def _wrapped():
        try:
            return await coro_fn()
        except (sqlite3.OperationalError, KeyError) as exc:
            raise AssertionError(
                f"pre-migration schema compatibility failed ({mode}): {exc}"
            ) from exc

    return asyncio.run(_wrapped())


def _build_template(tpl_dir: Path, *, migrated: bool, add_resreq_kind: bool) -> tuple[Path, dict]:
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
            expected_release="001-composite-subscriptions-p11",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_cols(db, "products")
        assert "service_kind" in _table_cols(db, "orders")
        assert "service_kind" in _table_cols(db, "test_config_plans")
        assert "service_kind" not in _table_cols(db, "reseller_requests")
        assert "service_kind" not in _table_cols(db, "configs")
        assert "service_kind" not in _table_cols(db, "custom_configs")
        if add_resreq_kind:
            with db._get_conn() as conn:
                conn.execute("ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT")
            assert "service_kind" in _table_cols(db, "reseller_requests")
    else:
        for tbl in (
            "products",
            "orders",
            "test_config_plans",
            "reseller_requests",
            "configs",
            "custom_configs",
            "custom_config_products",
        ):
            assert "service_kind" not in _table_cols(db, tbl)

    db.add_or_update_user(BUYER, "buyer5001", "Buyer")
    db.add_or_update_user(OTHER_BUYER, "buyer5002", "Other")
    category = db.add_category("Supply P11")
    p_primary = db.add_product(category, "Primary Legacy Supply", 1000)
    p_secondary = db.add_product(category, "Secondary Supply", 1000)
    p_leg2 = db.add_product(category, "Secondary Legacy Supply", 1000)
    p_other = db.add_product(category, "Other Supply", 1000)

    # id=1 unrelated non-fixed; id=2 selected multi-item fixed; id=3 allowed multi-item fixed; id=4 unrelated fixed.
    db.create_reseller_request(BUYER, 10, "Unrelated nonfixed")
    rid = db.create_reseller_request(
        BUYER,
        0,
        _compact_request_text(
            "Selected multi-item fixed",
            [{"product_id": p_primary, "quantity": 2}, {"product_id": p_secondary, "quantity": 4}],
        ),
        supply_model="fixed_product",
        supply_product_id=p_primary,
        supply_qty=2,
        bot_choice="none",
    )
    rid_allowed = db.create_reseller_request(
        BUYER,
        0,
        _compact_request_text(
            "Allowed multi-item fixed",
            [{"product_id": p_primary, "quantity": 1}, {"product_id": p_leg2, "quantity": 3}],
        ),
        supply_model="fixed_product",
        supply_product_id=p_primary,
        supply_qty=1,
        bot_choice="none",
    )
    rid_unrelated = db.create_reseller_request(
        BUYER,
        0,
        _compact_request_text(
            "Unrelated multi-item fixed",
            [{"product_id": p_primary, "quantity": 1}, {"product_id": p_other, "quantity": 2}],
        ),
        supply_model="fixed_product",
        supply_product_id=p_primary,
        supply_qty=1,
        bot_choice="none",
    )
    db.set_reseller_request_status(rid, "awaiting_payment", price_toman=900, payment_method="zarinpal")
    db.set_reseller_request_status(rid_allowed, "awaiting_payment", price_toman=900, payment_method="zarinpal")

    # Align order.id == rid and topup.id == rid for numeric namespace/kind collision tests.
    db.create_order(BUYER, p_primary, 1000)
    assert db.create_order(BUYER, p_primary, 1000) == rid
    db.create_topup(BUYER, 1000)
    assert db.create_topup(BUYER, 1000) == rid

    with db._get_conn() as conn:
        conn.execute(
            "INSERT INTO extra_gateway_invoices(id,gateway,kind,ref_id,user_id,amount_toman,payable_amount,status) "
            "VALUES(100,'tgstars','wallet_topup',90000,?,900,901,'completed')",
            (BUYER,),
        )
    with db._get_conn() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    return db_path, {
        "rid": rid,
        "rid_allowed": rid_allowed,
        "rid_unrelated": rid_unrelated,
        "p_primary": p_primary,
        "p_secondary": p_secondary,
        "p_leg2": p_leg2,
        "p_other": p_other,
    }


@pytest.fixture(scope="module")
def p11_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p11_templates")
    return {
        "premigration": _build_template(root / "premigration", migrated=False, add_resreq_kind=False),
        "migrated_v1": _build_template(root / "migrated_v1", migrated=True, add_resreq_kind=False),
        "migrated_resreq": _build_template(root / "migrated_resreq", migrated=True, add_resreq_kind=True),
    }


def _open_case(p11_templates, tmp_path: Path, monkeypatch, mode: str) -> SimpleNamespace:
    monkeypatch.setattr(database, "datetime", Clock)
    tpl_key = (
        "premigration"
        if mode == "premigration"
        else "migrated_resreq"
        if mode in {"request_only_composite", "multi_legacy"}
        else "migrated_v1"
    )
    tpl_path, ids = p11_templates[tpl_key]
    db_path = tmp_path / f"{mode}.db"
    shutil.copyfile(tpl_path, db_path)
    db = database.Database(str(db_path))

    if mode == "premigration":
        assert "service_kind" not in _table_cols(db, "products")
        assert "service_kind" not in _table_cols(db, "orders")
        assert "service_kind" not in _table_cols(db, "reseller_requests")
    elif mode == "secondary_composite":
        assert "service_kind" not in _table_cols(db, "reseller_requests")
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (ids["p_secondary"],))
    elif mode == "request_only_composite":
        with db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?", (ids["rid"],))
            conn.execute("UPDATE reseller_requests SET service_kind='legacy' WHERE id!=?", (ids["rid"],))
    elif mode == "multi_legacy":
        leg_text = _compact_request_text(
            "Selected multi-item legacy",
            [{"product_id": ids["p_primary"], "quantity": 2}, {"product_id": ids["p_leg2"], "quantity": 4}],
        )
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE reseller_requests SET request_text=?, service_kind='legacy' WHERE id=?",
                (leg_text, ids["rid"]),
            )
            conn.execute("UPDATE reseller_requests SET service_kind='legacy' WHERE id!=?", (ids["rid"],))
            # Unrelated composite catalog product + colliding composite order id == rid must NOT trigger false positives.
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (ids["p_other"],))
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (ids["rid"],))
    elif mode == "wallet_collision":
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (ids["p_secondary"],))
    elif mode == "nonfixed_secondary":
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (ids["p_secondary"],))
            conn.execute(
                "UPDATE reseller_requests SET supply_model='volume_credit', volume_gb=10, supply_product_id=? WHERE id=?",
                (ids["p_secondary"], ids["rid"]),
            )
    else:
        raise ValueError(mode)

    return SimpleNamespace(
        db=db,
        mode=mode,
        blocked=mode in BLOCKED_MODES,
        kind="wallet_topup" if mode == "wallet_collision" else "reseller_request",
        **ids,
    )


def _buttons(markup):
    return [[(b.text, b.callback_data, b.url) for b in row] for row in markup.inline_keyboard]


def _admin_list_keyboard(state: dict[int, dict], ids: list[int]):
    meta = egp.registry.GATEWAYS["zarinpal"]
    out = []
    for i in ids:
        r = state[i]
        line = [
            (
                f"{STATUS_TEXT[r['status']]} | {meta['icon']} {meta['title']} | {KIND_TEXT[r['kind']]} #{r['ref_id']} | {r['amount_toman']:,}",
                f"view_xgw_invoice:{i}",
                None,
            )
        ]
        if r["status"] == "pending":
            line += [
                ("🔄", f"check_xgw_invoice:{i}", None),
                ("❌", f"cancel_xgw_invoice:{i}", None),
            ]
        out.append(line)
    return out + [
        [("🔄 بروزرسانی", "adm_xgw_payments:zarinpal", None)],
        [("⬅️ بازگشت", "adm_cat:daily", None)],
    ]


# ---------------------------------------------------------------------------
# 1. Database SQL callers (database.py:5485,5497,5505,5516,5520) — 36 cases
# ---------------------------------------------------------------------------

SQL_ENTRIES = ("list_all", "list_gateway", "open", "expire", "purge", "cancel")
SQL_CASES = [(entry, mode) for entry in SQL_ENTRIES for mode in MODES]


@pytest.mark.parametrize("entry,mode", SQL_CASES, ids=[f"{e}-{m}" for e, m in SQL_CASES])
def test_p11_extra_sql_premigration_and_multiitem(p11_templates, tmp_path, monkeypatch, entry, mode):
    c = _open_case(p11_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        if entry in ("list_all", "list_gateway", "open"):
            chosen = _add_invoice(c, c.kind, c.rid, "new") if entry == "open" else None
            allowed = _add_invoice(c, "reseller_request", c.rid_allowed, "pending")
            wallet = _add_invoice(c, "wallet_topup", c.rid, "new")
            other_gw = _add_invoice(c, "wallet_topup", c.rid, "pending", "aqayepardakht")
            stars = _add_invoice(c, "wallet_topup", c.rid, "pending", "tgstars")
            terminal = _add_invoice(c, "wallet_topup", c.rid, "completed")
            if chosen is None:
                chosen = _add_invoice(c, c.kind, c.rid, "new")
            before = _rows(db)
            snapshot = dump(db)
            allowed_ids = [allowed, wallet, other_gw, stars, terminal, 100] + (
                [] if c.blocked else [chosen]
            )
            if entry == "open":
                expected = sorted(
                    i
                    for i in allowed_ids
                    if before[i]["status"] in {"new", "pending"} and before[i]["gateway"] != "tgstars"
                )
            else:
                expected = sorted(
                    [i for i in allowed_ids if entry != "list_gateway" or before[i]["gateway"] == "zarinpal"],
                    reverse=True,
                )

            def invoke(limit: int):
                if entry == "open":
                    return db.list_open_extra_invoices(limit)
                return db.list_extra_invoices(limit, "zarinpal" if entry == "list_gateway" else None)

            first = _call_no_schema_crash(lambda: invoke(1), mode)
            full = _call_no_schema_crash(lambda: invoke(50), mode)
            assert [dict(r) for r in first] == [before[i] for i in expected[:1]], (
                "p11 extra SQL exclusion before limit/order/gateway/open selection"
            )
            assert [dict(r) for r in full] == [before[i] for i in expected], (
                "p11 extra SQL exact allowed invoice selection and ordering"
            )
            assert dump(db) == snapshot, "p11 extra SQL listing has no writes"
            return

        if entry == "expire":
            cutoff = (
                Clock.utcnow() - timedelta(minutes=int(extra_gateway_registry.GATEWAYS["zarinpal"]["ttl_minutes"]))
            ).strftime("%Y-%m-%d %H:%M:%S")
            chosen = _add_invoice(c, c.kind, c.rid, "pending")
            a = _add_invoice(c, "reseller_request", c.rid_allowed, "new")
            b = _add_invoice(c, "reseller_request", c.rid_allowed, "pending")
            _add_invoice(c, "wallet_topup", c.rid, "pending", created=cutoff)
            _add_invoice(c, "reseller_request", c.rid_allowed, "completed")
            _add_invoice(c, "reseller_request", c.rid_allowed, "pending", "unknown-gateway")
            _add_invoice(c, "reseller_request", c.rid_allowed, "new", created="2026-12-03 12:00:00")
            before = _rows(db)
            expected = {i: dict(r) for i, r in before.items()}
            for i in [a, b] + ([] if c.blocked else [chosen]):
                expected[i].update(status="expired", updated_at=Clock.utcnow().isoformat())
            snapshot = dump(db)
            res = _call_no_schema_crash(db.expire_stale_extra_invoices, mode)
            assert res is None
            assert _rows(db) == expected, (
                "p11 extra SQL bulk expiry preserves composite secondary/request bytes and expires eligible rows"
            )
        elif entry == "purge":
            cutoff = (Clock.utcnow() - timedelta(days=7)).isoformat()
            chosen = _add_invoice(c, c.kind, c.rid, "completed", updated="2026-11-01T00:00:00")
            a = _add_invoice(c, "reseller_request", c.rid_allowed, "expired", updated="2026-11-01T00:00:00")
            b = _add_invoice(
                c, "reseller_request", c.rid_allowed, "cancelled", created="2026-11-01T00:00:00", updated=None
            )
            _add_invoice(c, "wallet_topup", c.rid, "completed", updated=cutoff)
            _add_invoice(
                c,
                "reseller_request",
                c.rid_allowed,
                "pending",
                created="2026-11-01T00:00:00",
                updated="2026-11-01T00:00:00",
            )
            _add_invoice(
                c,
                "reseller_request",
                c.rid_allowed,
                "expired",
                created="2026-11-01T00:00:00",
                updated="2026-12-03T12:00:00",
            )
            before = _rows(db)
            expected = {
                i: r for i, r in before.items() if i not in [a, b] + ([] if c.blocked else [chosen])
            }
            snapshot = dump(db)
            res = _call_no_schema_crash(lambda: db.purge_old_extra_invoices(7), mode)
            assert res is None
            assert _rows(db) == expected, (
                "p11 extra SQL bulk purge preserves composite secondary/request bytes and purges eligible rows"
            )
        else:
            chosen = _add_invoice(c, c.kind, c.rid)
            _add_invoice(c, "reseller_request", c.rid_allowed)
            _add_invoice(c, "wallet_topup", c.rid)
            before = _rows(db)
            expected = {i: r for i, r in before.items() if i != chosen or c.blocked}
            snapshot = dump(db)
            error = None
            result = None
            try:
                result = _call_no_schema_crash(lambda: db.cancel_and_delete_extra_invoice(chosen), mode)
            except ValueError as exc:
                error = str(exc)
            assert _rows(db) == expected, (
                "p11 extra SQL cancellation refuses composite secondary/request before DELETE"
            )
            if c.blocked:
                assert error is not None and "composite" in error.lower(), (
                    "p11 extra SQL explicit composite cancellation refusal"
                )
            else:
                assert error is None and result is None, "p11 extra SQL allowed cancellation succeeds"

        assert _non_invoice(dump(db)) == _non_invoice(snapshot), (
            "p11 extra SQL maintenance retains all non-invoice state"
        )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. Payment creation/reuse & payable (extra_gateway_payment.py:141,359) — 18 cases
# ---------------------------------------------------------------------------

PAYABLE_ENTRIES = ("create_new", "create_reuse", "payable")
PAYABLE_CASES = [(entry, mode) for entry in PAYABLE_ENTRIES for mode in MODES]


@pytest.mark.parametrize("entry,mode", PAYABLE_CASES, ids=[f"{e}-{m}" for e, m in PAYABLE_CASES])
def test_p11_extra_payable_premigration_and_multiitem(
    p11_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    c = _open_case(p11_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        key = "zarinpal"
        events = []
        monkeypatch.setattr(egp, "API_BASE_URL", "https://shop.example.invalid")
        db.set_setting(egp.registry.enable_setting(key), "1")
        db.set_setting("zarinpal_merchant_id", "synthetic-key")
        assert egp.is_available(db, key)

        _add_invoice(c, c.kind, c.rid, "pending", "aqayepardakht")
        _add_invoice(c, "wallet_topup" if c.kind == "reseller_request" else "reseller_request", c.rid)
        _add_invoice(c, c.kind, c.rid_allowed)
        cached = _add_invoice(c, c.kind, c.rid) if entry in {"create_reuse", "payable"} else None

        before = _rows(db)
        snapshot = dump(db)
        order_before = dict(db.get_order(c.rid))
        req_before = dict(db.get_reseller_request(c.rid))

        orig_pending = db.get_pending_extra_invoice_for_ref

        def observed_pending(*a):
            events.append(("lookup", a, _rows(db)))
            return orig_pending(*a)

        monkeypatch.setattr(db, "get_pending_extra_invoice_for_ref", observed_pending)
        orig_create = db.create_extra_invoice

        def observed_create(*a, **kw):
            events.append(("persist", a, kw, _rows(db)))
            return orig_create(*a, **kw)

        monkeypatch.setattr(db, "create_extra_invoice", observed_create)
        orig_result = egp._result

        def observed_result(row):
            events.append(("result", dict(row), _rows(db)))
            return orig_result(row)

        monkeypatch.setattr(egp, "_result", observed_result)

        async def fake_remote(*a):
            events.append(("remote", a, _rows(db)))
            return {"remote_id": REMOTE, "payment_url": URL, "meta": META.copy()}

        monkeypatch.setattr(egp.clients, "zarinpal_create", fake_remote)
        tokens = iter(["abcd1234", "abcd1235", "abcd1236"])
        monkeypatch.setattr(egp.secrets, "token_hex", lambda n: next(tokens))

        if entry == "payable":
            inv_row = db.get_extra_invoice(cached)
            res = _arun_no_schema_crash(lambda: egp.ref_still_payable(db, inv_row), mode)
            assert res is (not c.blocked), "p11 ref_still_payable composite admission before True"
            assert dump(db) == snapshot and events == [], "p11 ref_still_payable has no DB side effects"
            assert dict(db.get_order(c.rid)) == order_before
            assert dict(db.get_reseller_request(c.rid)) == req_before
            return

        reason = None
        result = None
        try:
            result = _arun_no_schema_crash(
                lambda: egp.create_invoice_for(
                    db, TENANT, BUYER, key, c.kind, c.rid, 900, "P11 multi-item fixed request"
                ),
                mode,
            )
        except egp.ExtraGatewayError as exc:
            reason = str(exc)

        if c.blocked:
            assert events == [] and dump(db) == snapshot, (
                "p11 create_invoice_for crossed lookup/remote/persist/result boundary"
            )
            assert reason is not None and "composite" in reason.lower(), (
                "p11 create_invoice_for explicit composite refusal"
            )
            assert URL not in reason + caplog.text and "synthetic-key" not in reason + caplog.text
            return

        assert reason is None and isinstance(result, dict), "p11 create_invoice_for allowed invoice admitted"
        assert events[0] == ("lookup", (key, c.kind, c.rid), before)
        after = _rows(db)
        if entry == "create_reuse":
            selected = before[cached]
            assert events == [("lookup", (key, c.kind, c.rid), before), ("result", selected, before)]
            assert dump(db) == snapshot
            assert result == {
                "invoice_id": cached,
                "payment_url": selected["payment_url"],
                "meta": json.loads(selected["meta"]),
                "payable_amount": 901,
                "gateway": key,
            }
        else:
            number = ("w" if c.kind == "wallet_topup" else "r") + str(c.rid) + "xabcd1234"
            cb = f"https://shop.example.invalid/api/pay-return/zarinpal?b={TENANT}"
            assert [e[0] for e in events] == ["lookup", "remote", "persist", "result"]
            assert events[1] == ("remote", ("synthetic-key", 900, cb, "P11 multi-item fixed request", number), before)
            iid = result["invoice_id"]
            assert iid not in before and after.keys() == before.keys() | {iid}
            assert result == {
                "invoice_id": iid,
                "payment_url": URL,
                "meta": META,
                "payable_amount": 900,
                "gateway": key,
            }
            assert _non_invoice(dump(db)) == _non_invoice(snapshot)

        # Repeat safety: second call reuses pending invoice without new remote or DB write.
        saved = dump(db)
        events.clear()
        repeat = _arun_no_schema_crash(
            lambda: egp.create_invoice_for(
                db, TENANT, BUYER, key, c.kind, c.rid, 900, "P11 multi-item fixed request"
            ),
            mode,
        )
        assert repeat == result and [e[0] for e in events] == ["lookup", "result"] and dump(db) == saved
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. Payment settlement (extra_gateway_payment.py:243,332,371) — 24 cases
# ---------------------------------------------------------------------------

SETTLEMENT_ENTRIES = ("check_paid", "check_cached", "process", "stars")
SETTLEMENT_CASES = [(entry, mode) for entry in SETTLEMENT_ENTRIES for mode in MODES]


@pytest.mark.parametrize("entry,mode", SETTLEMENT_CASES, ids=[f"{e}-{m}" for e, m in SETTLEMENT_CASES])
def test_p11_extra_settlement_premigration_and_multiitem(
    p11_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    c = _open_case(p11_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        key = "tgstars" if entry == "stars" else "zarinpal"
        sibling = _add_invoice(c, "wallet_topup", c.rid, "pending", key)
        iid = _add_invoice(
            c, c.kind, c.rid, "completed" if entry == "check_cached" else "pending", key
        )
        meta_init = {"retained": "p11-selected", "charge_id": "old-charge", "quantity": 4}
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE extra_gateway_invoices SET meta=? WHERE id=?",
                (json.dumps(meta_init), iid),
            )
        db.set_setting("zarinpal_merchant_id", "synthetic-key")
        invoice = db.get_extra_invoice(iid)
        before = _rows(db)
        snapshot = dump(db)
        events = []

        for name, label in [
            ("claim_extra_invoice", "claim"),
            ("merge_extra_invoice_meta", "merge"),
            ("release_extra_invoice", "release"),
            ("update_extra_invoice_status", "status"),
            ("get_extra_invoice", "read"),
        ]:
            orig = getattr(db, name)

            def observe(*a, _label=label, _orig=orig, **kw):
                events.append((_label, a, kw, _rows(db)))
                return _orig(*a, **kw)

            monkeypatch.setattr(db, name, observe)

        class Bot:
            async def send_message(self, uid, text, **kw):
                events.append(("send", uid, text, kw, _rows(db)))

        bot = Bot()

        async def notifier(*a):
            events.append(("notifier", a, _rows(db)))

        async def delivery(dbarg, botarg, row, notify=None):
            events.append(("deliver", dbarg is db, botarg is bot, dict(row), notify is notifier, _rows(db)))
            return DELIVERY_TEXT

        monkeypatch.setattr(egp, "deliver", delivery)

        if entry == "process":
            # Intentionally permissive check_invoice: caller process_invoice must enforce its own guard.
            async def permissive_check(dbarg, row):
                events.append(("check", dbarg is db, dict(row), _rows(db)))
                dbarg.claim_extra_invoice(row["id"])
                return "verified_now"

            monkeypatch.setattr(egp, "check_invoice", permissive_check)
        else:
            orig_remote = egp._remote_state

            async def observed_remote(dbarg, row):
                events.append(("remote", dbarg is db, dict(row), _rows(db)))
                return await orig_remote(dbarg, row)

            monkeypatch.setattr(egp, "_remote_state", observed_remote)

            async def fake_verify(*a):
                events.append(("verify", a, _rows(db)))
                return egp.clients.PAID

            monkeypatch.setattr(egp.clients, "zarinpal_verify", fake_verify)

        async def invoke():
            if entry.startswith("check"):
                return await egp.check_invoice(db, invoice)
            if entry == "process":
                return await egp.process_invoice(db, bot, invoice, notifier)
            return await egp.process_stars_payment(db, bot, iid, BUYER, 901, "XTR", CHARGE, notifier)

        result = _arun_no_schema_crash(invoke, mode)
        text = result[0] if entry == "process" else result

        if c.blocked:
            assert [e for e in events if e[0] != "read"] == [] and dump(db) == snapshot, (
                "p11 settlement crossed remote/claim/metadata/handoff boundary"
            )
            assert isinstance(text, str) and "composite" in text.lower(), (
                "p11 settlement explicit composite refusal"
            )
            if entry != "stars":
                assert text.startswith("error:") and (entry != "process" or result[1] == "")
            assert CHARGE not in text + caplog.text and "synthetic-key" not in text + caplog.text
            return

        expected_result = (
            "already_delivered"
            if entry == "check_cached"
            else "verified_now"
            if entry == "check_paid"
            else ("verified_now", DELIVERY_TEXT)
            if entry == "process"
            else DELIVERY_TEXT
        )
        assert result == expected_result, "p11 allowed settlement exact result"
        after = _rows(db)
        assert after[sibling] == before[sibling], "p11 settlement sibling bytes retained"
        expected = {i: dict(r) for i, r in before.items()}
        names = [e[0] for e in events]
        if entry == "check_cached":
            assert events == [] and dump(db) == snapshot
            return
        expected[iid].update(status="completed", updated_at=Clock.utcnow().isoformat())
        if entry == "check_paid":
            assert events == [
                ("remote", True, dict(invoice), before),
                ("verify", ("synthetic-key", 900, f"remote-{c.rid}"), before),
                ("claim", (iid,), {}, before),
            ]
        elif entry == "process":
            assert names == ["check", "claim", "deliver"]
            assert events[2] == ("deliver", True, True, dict(invoice), True, expected)
        else:
            merged_meta = json.dumps(dict(meta_init, charge_id=CHARGE), ensure_ascii=False)
            expected[iid]["meta"] = merged_meta
            assert names == ["read", "merge", "claim", "read", "deliver"]
            assert events[1] == ("merge", (iid, {"charge_id": CHARGE}), {}, before)
            assert events[4] == ("deliver", True, True, expected[iid], True, expected)
        assert after == expected and _non_invoice(dump(db)) == _non_invoice(snapshot)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. Registered Telegram user entries (extra_gateway_user.py:69,87,101) — 18 cases
# ---------------------------------------------------------------------------

USER_ENTRIES = ("pre", "success", "callback")
USER_CASES = [(entry, mode) for entry in USER_ENTRIES for mode in MODES]


@pytest.mark.parametrize("entry,mode", USER_CASES, ids=[f"{e}-{m}" for e, m in USER_CASES])
def test_p11_extra_user_entries_premigration_and_multiitem(
    p11_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    c = _open_case(p11_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        key = "zarinpal" if entry == "callback" else "tgstars"
        _add_invoice(c, "wallet_topup", c.rid, "pending", key)
        iid = _add_invoice(c, c.kind, c.rid, "pending", key)
        invoice = dict(db.get_extra_invoice(iid))
        snapshot = dump(db)
        events = []
        reads = []

        orig_read = db.get_extra_invoice

        def observed_read(*a, **kw):
            reads.append((a, kw))
            return orig_read(*a, **kw)

        monkeypatch.setattr(db, "get_extra_invoice", observed_read)

        async def notifier(*a):
            events.append(("notify", a, _rows(db)))

        monkeypatch.setitem(egp._order_notifiers, id(db), notifier)

        class Bot:
            async def send_message(self, recipient, text, **kw):
                events.append(("bot_send", recipient, text, kw))

        bot = Bot()

        # Intentionally permissive downstream functions: entry must enforce its own guard.
        async def permissive_payable(dbarg, row):
            events.append(("payable", dbarg is db, dict(row)))
            return True

        async def permissive_stars(dbarg, botarg, selected_id, payer, amount, currency, charge, notify=None):
            events.append(
                ("stars", dbarg is db, botarg is bot, selected_id, payer, amount, currency, charge, notify is notifier)
            )
            return DELIVERY_TEXT

        async def permissive_process(dbarg, botarg, row, notify=None):
            events.append(("process", dbarg is db, botarg is bot, dict(row), notify is notifier))
            return ("error:composite downstream", "") if c.blocked else ("verified_now", DELIVERY_TEXT)

        monkeypatch.setattr(egp, "ref_still_payable", permissive_payable)
        monkeypatch.setattr(egp, "process_stars_payment", permissive_stars)
        monkeypatch.setattr(egp, "process_invoice", permissive_process)

        actor = SimpleNamespace(id=BUYER)

        class Message:
            from_user = actor
            chat = SimpleNamespace(id=BUYER)
            successful_payment = SimpleNamespace(
                invoice_payload=f"xg:{iid}",
                total_amount=901,
                currency="XTR",
                telegram_payment_charge_id=CHARGE,
            )

            async def answer(self, text, **kw):
                events.append(("message", self.chat.id, text, kw))

        message = Message()

        async def query_answer(**kw):
            events.append(("query", BUYER, kw))

        query = SimpleNamespace(
            invoice_payload=f"xg:{iid}",
            from_user=actor,
            total_amount=901,
            currency="XTR",
            answer=query_answer,
        )

        async def callback_answer(text=None, **kw):
            events.append(("callback", BUYER, text, kw))

        call = SimpleNamespace(
            data=f"xgw_check:{iid}", from_user=actor, message=message, answer=callback_answer
        )

        async def invoke():
            router = Router()
            user.register_early(router, db, True)
            observer, name, event = {
                "pre": ("pre_checkout_query", "stars_pre_checkout", query),
                "success": ("message", "stars_successful_payment", message),
                "callback": ("callback_query", "cb_check_extra_gateway", call),
            }[entry]
            handlers = [h for h in getattr(router, observer).handlers if h.callback.__name__ == name]
            assert len(handlers) == 1
            accepted, _ = await handlers[0].check(event)
            assert accepted
            if entry == "pre":
                await handlers[0].callback(event)
            else:
                await handlers[0].callback(event, bot)

        _arun_no_schema_crash(invoke, mode)
        assert dump(db) == snapshot

        if c.blocked:
            assert not any(
                e[0] in ("stars", "process", "bot_send", "notify")
                or (e[0] == "query" and e[2].get("ok") is True)
                or (e[0] == "callback" and e[2] == PROGRESS_USER)
                for e in events
            ), "p11 user entry refusal must precede authorization/progress/processor"
            answers = [e for e in events if e[0] in ("query", "message", "callback")]
            assert len(answers) == 1 and "composite" in str(answers[0]).lower(), (
                "p11 user entry explicit composite refusal"
            )
            if entry == "pre":
                assert answers[0][1] == BUYER and answers[0][2].get("ok") is False
            elif entry == "callback":
                assert answers[0][1] == BUYER and answers[0][3].get("show_alert") is True
            else:
                assert answers[0][1] == BUYER
            assert CHARGE not in str(answers) + caplog.text and "remote-" not in str(answers) + caplog.text
            return

        if entry == "pre":
            assert events == [("payable", True, invoice), ("query", BUYER, {"ok": True})]
        elif entry == "success":
            assert events == [
                ("stars", True, True, iid, BUYER, 901, "XTR", CHARGE, True),
                ("message", BUYER, DELIVERY_TEXT, {}),
            ]
        else:
            assert events == [
                ("callback", BUYER, PROGRESS_USER, {}),
                ("process", True, True, invoice, True),
                ("message", BUYER, DELIVERY_TEXT, {}),
            ]
        assert all(a == ((iid,), {}) for a in reads)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 5. Background poll loop (extra_gateway_payment.py:392) — 6 cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_p11_extra_poll_loop_premigration_and_multiitem(p11_templates, tmp_path, monkeypatch, caplog, mode):
    c = _open_case(p11_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        fresh = dict(created="2026-12-03 12:00:00", updated="2026-12-03T12:00:00")
        chosen = _add_invoice(c, c.kind, c.rid, **fresh)
        allowed = _add_invoice(c, "reseller_request", c.rid_allowed, **fresh)
        other_ref = db.create_topup(OTHER_BUYER, 900)
        wallet = _add_invoice(c, "wallet_topup", other_ref, **fresh)
        with db._get_conn() as conn:
            conn.execute("UPDATE extra_gateway_invoices SET user_id=? WHERE id=?", (OTHER_BUYER, wallet))
        _add_invoice(c, "wallet_topup", c.rid, gateway="tgstars", **fresh)
        stale = _add_invoice(c, "wallet_topup", c.rid)
        terminal = _add_invoice(c, "wallet_topup", c.rid, "completed", updated="2026-11-01T00:00:00")

        before = _rows(db)
        snapshot = dump(db)
        expired = {i: dict(r) for i, r in before.items()}
        expired[stale].update(status="expired", updated_at=Clock.utcnow().isoformat())
        after = {i: r for i, r in expired.items() if i != terminal}
        events = []
        coro = None

        def cache():
            return dict(coro.cr_frame.f_locals["last_checked"])

        for method, label in [
            ("expire_stale_extra_invoices", "expire"),
            ("purge_old_extra_invoices", "purge"),
            ("list_open_extra_invoices", "list"),
        ]:
            orig = getattr(db, method)

            def observed(*a, _orig=orig, _label=label, **kw):
                res = _orig(*a, **kw)
                events.append((_label, a, kw, _rows(db)))
                if _label == "list":
                    # Permissive return so poll_loop's own per-invoice guard is always tested independently.
                    assert [r["id"] for r in res] in ([chosen, allowed, wallet], [allowed, wallet])
                    return [db.get_extra_invoice(i) for i in (chosen, allowed, wallet)]
                return res

            monkeypatch.setattr(db, method, observed)

        class Bot:
            async def send_message(self, uid, text, **kw):
                events.append(("send", uid, text, kw, cache(), _rows(db)))

        bot = Bot()

        async def permissive_process(dbarg, botarg, invoice):
            events.append(("process", dbarg is db, botarg is bot, dict(invoice), cache(), _rows(db)))
            return "verified_now", f"delivery:{invoice['id']}"

        async def stop(interval):
            events.append(("sleep", interval, cache(), _rows(db)))
            raise asyncio.CancelledError

        monkeypatch.setattr(egp, "process_invoice", permissive_process)
        monkeypatch.setattr(egp.asyncio, "get_running_loop", lambda: SimpleNamespace(time=lambda: 100.0))
        monkeypatch.setattr(egp.asyncio, "sleep", stop)

        coro = egp.poll_loop(bot, db, 17)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(coro)

        schema_errors = [
            rec
            for rec in caplog.records
            if rec.exc_info and isinstance(rec.exc_info[1], (sqlite3.OperationalError, KeyError))
        ]
        assert not schema_errors, (
            f"pre-migration schema compatibility failed ({mode}) inside poll_loop: "
            f"{[str(r.exc_info[1]) for r in schema_errors]}"
        )
        assert _rows(db) == after and _non_invoice(dump(db)) == _non_invoice(snapshot)
        assert events[:3] == [
            ("expire", (), {}, expired),
            ("purge", (7,), {}, after),
            ("list", (100,), {}, after),
        ], "p11 poll_loop exact housekeeping order"

        processes = [e for e in events if e[0] == "process"]
        sends = [e for e in events if e[0] == "send"]
        sleeps = [e for e in events if e[0] == "sleep"]
        eligible = [allowed, wallet] if c.blocked else [chosen, allowed, wallet]
        assert [e[3]["id"] for e in processes] == eligible and len(sleeps) == 1 and sleeps[0][1] == 17, (
            "p11 poll_loop composite admission before processor"
        )
        expected_cache = {}
        expected_tail = []
        if c.blocked:
            refusals = [e for e in sends if "composite" in e[2].lower()]
            assert (
                len(refusals) == 1
                and refusals[0][1] == BUYER
                and refusals[0][3] == {}
                and refusals[0][4] == {}
            ), "p11 poll_loop explicit composite refusal before protected cache insert"
            assert "remote-" not in refusals[0][2] + caplog.text
            expected_tail.append(refusals[0])
        for ident in eligible:
            expected_cache[ident] = 100.0
            expected_tail.extend(
                [
                    ("process", True, True, after[ident], dict(expected_cache), after),
                    ("send", after[ident]["user_id"], f"delivery:{ident}", {}, dict(expected_cache), after),
                ]
            )
        expected_tail.append(("sleep", 17, dict(expected_cache), after))
        assert events[3:] == expected_tail
        assert sleeps[0][2] == expected_cache
        if c.blocked:
            assert chosen not in expected_cache
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 6. Admin callbacks (extra_gateway_admin.py:89,94,236,274,296) — 32 cases
# ---------------------------------------------------------------------------

ADMIN_CASES = [
    (entry, mode)
    for entry in ("loader", "list", "view", "cancel", "check")
    for mode in MODES
] + [
    ("list_outside", "secondary_composite"),
    ("list_outside", "request_only_composite"),
]


@pytest.mark.parametrize("entry,mode", ADMIN_CASES, ids=[f"{e}-{m}" for e, m in ADMIN_CASES])
def test_p11_extra_admin_premigration_and_multiitem(
    p11_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    c = _open_case(p11_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        fresh = dict(created="2026-12-03 12:00:00", updated="2026-12-03T12:00:00")
        _add_invoice(c, "wallet_topup", c.rid, **fresh)
        iid = _add_invoice(c, c.kind, c.rid, **fresh)
        old_terminal = stale = ordinary_terminal = None
        listing = entry in ("loader", "list", "list_outside")
        if listing:
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE extra_gateway_invoices SET created_at='2026-11-01 00:00:00', "
                    "updated_at='2026-11-01T00:00:00' WHERE id=?",
                    (iid,),
                )
            old_terminal = _add_invoice(c, c.kind, c.rid, "completed", updated="2026-11-01T00:00:00")
            stale = _add_invoice(c, "wallet_topup", c.rid)
            ordinary_terminal = _add_invoice(c, "wallet_topup", c.rid, "completed", updated="2026-11-01T00:00:00")
            if entry == "list_outside":
                for _ in range(51):
                    _add_invoice(c, "wallet_topup", c.rid, **fresh)

        before = _rows(db)
        snapshot = dump(db)
        selected = before[iid]
        events = []
        reads = []
        actor = SimpleNamespace(id=OWNER)

        expired = {i: dict(r) for i, r in before.items()}
        after = {i: dict(r) for i, r in before.items()}
        if listing:
            expire_ids = [stale] + ([] if c.blocked else [iid])
            remove_ids = [ordinary_terminal] + ([] if c.blocked else [old_terminal])
            for i in expire_ids:
                expired[i].update(status="expired", updated_at=Clock.utcnow().isoformat())
            after = {i: r for i, r in expired.items() if i not in remove_ids}
        elif entry == "cancel" and not c.blocked:
            after.pop(iid)

        orig_read = db.get_extra_invoice

        def observed_read(*a, **kw):
            reads.append((a, kw))
            return orig_read(*a, **kw)

        monkeypatch.setattr(db, "get_extra_invoice", observed_read)

        for method, label in [
            ("expire_stale_extra_invoices", "expire"),
            ("purge_old_extra_invoices", "purge"),
            ("list_extra_invoices", "list"),
        ]:
            orig = getattr(db, method)

            def observed(*a, _orig=orig, _label=label, **kw):
                res = _orig(*a, **kw)
                ev = (_label, a, kw, _rows(db))
                events.append(ev + ([r["id"] for r in res],) if _label == "list" else ev)
                return res

            monkeypatch.setattr(db, method, observed)

        orig_cancel = db.cancel_and_delete_extra_invoice

        def observed_cancel(*a, **kw):
            events.append(("delete", a, kw, _rows(db)))
            # Permissive DB delete for blocked mode so callback guard cannot be masked by DB guard.
            if c.blocked:
                with db._get_conn() as conn:
                    conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (a[0],))
            else:
                return orig_cancel(*a, **kw)

        monkeypatch.setattr(db, "cancel_and_delete_extra_invoice", observed_cancel)

        async def notifier(*a):
            events.append(("notify", a))

        monkeypatch.setitem(egp._order_notifiers, id(db), notifier)

        class Bot:
            async def send_message(self, recipient, text, **kw):
                events.append(("bot_send", recipient, text, kw, _rows(db)))

        bot = Bot()

        async def permissive_process(*a, **kw):
            events.append(
                (
                    "process",
                    len(a),
                    a[0] is db,
                    a[1] is bot,
                    dict(a[2]),
                    kw,
                    egp._order_notifiers.get(id(a[0])) is notifier,
                    _rows(db),
                )
            )
            return "verified_now", DELIVERY_TEXT

        monkeypatch.setattr(egp, "process_invoice", permissive_process)

        class Message:
            chat = SimpleNamespace(id=OWNER)
            from_user = actor

            async def answer(self, text, **kw):
                events.append(("message", self.chat.id, text, kw, _rows(db)))

        message = Message()

        async def answer(text=None, **kw):
            events.append(("answer", OWNER, text, kw, _rows(db)))

        data = "adm_xgw_payments:zarinpal" if listing else f"{entry}_xgw_invoice:{iid}"
        call = SimpleNamespace(from_user=actor, data=data, message=message, answer=answer)

        def access(uid):
            events.append(("actor", uid))
            return uid == OWNER

        async def replace(target, text, **kw):
            events.append(
                (
                    "render",
                    target is call,
                    getattr(getattr(target, "from_user", None), "id", None),
                    getattr(getattr(getattr(target, "message", None), "chat", None), "id", None),
                    text,
                    _buttons(kw["reply_markup"]),
                    _rows(db),
                )
            )

        async def unused(*a, **kw):
            raise AssertionError("unassigned admin settings effect")

        def callback_id(raw_data, prefix):
            assert raw_data.startswith(prefix + ":")
            return int(raw_data.split(":")[1])

        async def invoke():
            router = Router()
            admin.register(router, db, True, access, access, unused, replace, unused, callback_id)
            name = "cb_xgw_payments" if listing else f"cb_{entry}_xgw_invoice"
            handlers = [h for h in router.callback_query.handlers if h.callback.__name__ == name]
            assert len(handlers) == 1
            if entry == "loader":
                show = inspect.getclosurevars(handlers[0].callback).nonlocals["_show_invoices"]
                load = inspect.getclosurevars(show).nonlocals["_load_invoices"]
                return await load("zarinpal")
            accepted, _ = await handlers[0].check(call)
            assert accepted
            if entry == "check":
                return await handlers[0].callback(call, bot)
            return await handlers[0].callback(call)

        result = _arun_no_schema_crash(invoke, mode)

        def visible(state: dict[int, dict]) -> list[int]:
            return sorted(
                [
                    i
                    for i, r in state.items()
                    if r["gateway"] == "zarinpal"
                    and not (c.blocked and r["kind"] == "reseller_request" and r["ref_id"] == c.rid)
                ],
                reverse=True,
            )[:50]

        def house(state: dict[int, dict], expired_state: dict[int, dict]):
            return [
                ("expire", (), {}, expired_state),
                ("purge", (7,), {}, state),
                ("list", (50, "zarinpal"), {}, state, visible(state)),
            ]

        meta = egp.registry.GATEWAYS["zarinpal"]
        list_text = (
            f"{meta['icon']} پرداخت‌های {meta['title']}\n\n"
            "این پرداخت‌ها به‌صورت خودکار تایید می‌شوند و در بخش سفارش‌ها/شارژهای دستی نمایش داده نمی‌شوند."
        )

        if entry == "loader":
            assert _rows(db) == after, "p11 admin loader protects composite SQL expiry/purge/list"
            assert [dict(r) for r in result] == [after[i] for i in visible(after)]
            assert events == house(after, expired)
        elif entry in ("list", "list_outside"):
            if c.blocked:
                assert _rows(db) == before and not any(e[0] in ("expire", "purge") for e in events), (
                    "p11 admin mixed listing refuses before global housekeeping even outside page 50"
                )
                alerts = [e for e in events if e[0] == "answer" and e[3].get("show_alert")]
                assert len(alerts) == 1 and "composite" in str(alerts[0]).lower(), (
                    "p11 admin mixed listing explicit composite alert"
                )
                assert events[0] == ("actor", OWNER) and events[1] == alerts[0]
                expected_events = [
                    ("actor", OWNER),
                    alerts[0],
                    ("list", (50, "zarinpal"), {}, before, visible(before)),
                    ("render", True, OWNER, OWNER, list_text, _admin_list_keyboard(before, visible(before)), before),
                    ("answer", OWNER, None, {}, before),
                ]
                assert events == expected_events
                if entry == "list_outside":
                    assert iid not in visible(before) and len(visible(before)) == 50
            else:
                expected_events = [
                    ("actor", OWNER),
                    *house(after, expired),
                    ("render", True, OWNER, OWNER, list_text, _admin_list_keyboard(after, visible(after)), after),
                    ("answer", OWNER, None, {}, after),
                ]
                assert events == expected_events and _rows(db) == after
        elif c.blocked:
            assert _rows(db) == before and not any(
                e[0] in ("render", "delete", "process", "message", "bot_send", "expire", "purge", "list")
                or (e[0] == "answer" and e[2] == PROGRESS_ADMIN)
                for e in events
            ), "p11 admin refusal before render/delete/ack/verify"
            assert (
                len(events) == 2
                and events[0] == ("actor", OWNER)
                and events[1][0:2] == ("answer", OWNER)
                and events[1][3] == {"show_alert": True}
                and "composite" in str(events[1][2]).lower()
            ), "p11 admin explicit composite refusal alert"
            public = str([e[2] for e in events if e[0] == "answer"]) + caplog.text
            assert "remote-" not in public and "https://" not in public
        elif entry == "view":
            text = (
                f"{meta['icon']} فاکتور {meta['title']} #{iid}\n"
                f"{KIND_TEXT[c.kind]}: #{c.rid}\n"
                f"👤 کاربر: {BUYER}\n"
                "💰 مبلغ: 900 تومان\n"
                "💳 مبلغ قابل پرداخت: 901 تومان\n"
                f"🔖 شناسه درگاه: remote-{c.rid}\n"
                "📌 وضعیت: 🟠 در انتظار\n"
                f"🕐 ایجاد: {selected['created_at']}"
            )
            kb = [
                [("🔗 باز کردن فاکتور", None, selected["payment_url"])],
                [("🔄 بررسی وضعیت", f"check_xgw_invoice:{iid}", None)],
                [("❌ لغو و حذف فاکتور", f"cancel_xgw_invoice:{iid}", None)],
                [("⬅️ بازگشت", "adm_xgw_payments:zarinpal", None)],
            ]
            assert events == [
                ("actor", OWNER),
                ("render", True, OWNER, OWNER, text, kb, before),
                ("answer", OWNER, None, {}, before),
            ]
            assert _rows(db) == before
        elif entry == "cancel":
            expected_events = [
                ("actor", OWNER),
                ("delete", (iid,), {}, before),
                ("answer", OWNER, CANCEL_ADMIN, {}, after),
                *house(after, after),
                ("render", True, OWNER, OWNER, list_text, _admin_list_keyboard(after, visible(after)), after),
            ]
            assert events == expected_events and _rows(db) == after
        else:
            assert events == [
                ("actor", OWNER),
                ("answer", OWNER, PROGRESS_ADMIN, {}, before),
                ("process", 3, True, True, selected, {}, True, before),
                ("message", OWNER, DELIVERY_TEXT, {}, before),
            ]
            assert _rows(db) == before

        if entry in ("view", "cancel", "check") and not c.blocked:
            assert reads == [((iid,), {})]
        assert _non_invoice(dump(db)) == _non_invoice(snapshot)
    finally:
        db.close()
