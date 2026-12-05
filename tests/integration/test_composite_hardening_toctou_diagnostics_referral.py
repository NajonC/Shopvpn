"""T050-CG-P14: Strict hardening — bulk TOCTOU, sanitized exclusion diagnostics & referral free-config hooks (T050 / T052–T053).

Closes ALL remaining combined audit gaps:
1. Part (a) — Bulk expiry/purge TOCTOU tests on P40/P42/P44/P46 (findings.tsv:L145-152, 8 methods):
   - database.py:5126,5143 (expire_stale_crypto_invoices, purge_old_crypto_invoices)
   - database.py:5205,5220 (expire_stale_abangateway_invoices, purge_old_abangateway_invoices)
   - database.py:5293,5309 (expire_stale_blupal_invoices, purge_old_blupal_invoices)
   - database.py:5371,5387 (expire_stale_noapay_invoices, purge_old_noapay_invoices)
2. Part (b) — Explicit sanitized exclusion diagnostics on silent mixed-list filters (findings.tsv:L172-178,L186-189, 11 callers):
   - handlers_user.py:2844 _show_my_orders_list
   - handlers_user.py:2615 cb_account_orders
   - handlers_user.py:2861 cb_my_orders_back
   - handlers_user.py:3545 cb_service_renew_start
   - handlers_user.py:2302 reseller_panel_open
   - handlers_user.py:4830 _resreq_ask_supply_product
   - handlers_admin.py:1337 cb_admin_random_cfg
   - database.py:5485 list_extra_invoices
   - database.py:5497 list_open_extra_invoices
   - database.py:5505 expire_stale_extra_invoices
   - database.py:5520 purge_old_extra_invoices
3. Part (c) — Referral free-config reward product configuration hooks (handlers_admin.py:3446-3469):
   - handlers_admin.py:3446 cb_admin_referral_freeconfig_product
   - handlers_admin.py:3453 cb_admin_referral_freeconfig_setprod

All tests run on real composite.migrations.migrate v1 and unmigrated schemas with ZERO DB row-reader
monkeypatching and ZERO synthetic configs/custom_configs.service_kind columns.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import shutil
import sqlite3
from types import SimpleNamespace

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery,
    FakeMessage,
    FakeUser,
    RecordingBot,
    TelegramLog,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

from composite import migrations
import database
import handlers_admin
import handlers_user
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
STAFF_ADMIN = 9002
STAFF_MID = 9003
BUYER = 5101
OTHER = 5102
RESELLER = 5201

SECRET_PANEL_PASS = "p14-synthetic-panel-pass"
SECRET_SUB_URL = "https://secret.example.invalid/p14-custom-sub"
SECRET_POOL_LINK = "vless://p14-secret-pool-link"
SECRET_EXTRA_REMOTE = "p14-secret-remote-id"
SECRET_EXTRA_ORDER = "p14-secret-order-num"
SECRET_INVOICE_TOKEN = "p14-secret-invoice-tok"


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 5, 12, 0, 0)


NOW = Clock.utcnow().isoformat()
OLD = "2026-11-01T00:00:00"
OLD_SPACE = "2026-11-01 00:00:00"
FUTURE = "2027-01-01T00:00:00"
FUTURE_SPACE = "2027-01-01 00:00:00"


def _table_cols(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _table_rows(db: database.Database, table: str) -> dict[int, dict]:
    with db._get_conn() as conn:
        return {r["id"]: dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()}


def _non_table(state: list[str], table: str) -> list[str]:
    return [
        x
        for x in state
        if not x.startswith(f'INSERT INTO "{table}"')
        and not x.startswith(f"INSERT INTO \"sqlite_sequence\" VALUES('{table}'")
    ]


def _flat_callbacks(markup) -> list[str]:
    out = []
    for row in getattr(markup, "inline_keyboard", []):
        for btn in row:
            if btn.callback_data:
                out.append(btn.callback_data)
    return out


def _make_state(user_id: int, chat_id: int) -> FSMContext:
    storage = MemoryStorage()
    return FSMContext(storage=storage, key=StorageKey(bot_id=1, chat_id=chat_id, user_id=user_id))


def _build_template(tpl_dir: Path, *, migrated: bool) -> tuple[Path, dict]:
    tpl_dir.mkdir(parents=True, exist_ok=True)
    db_path = tpl_dir / "template.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    db.close()

    if migrated:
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
            expected_release="001-composite-subscriptions-p14",
        )

    db = database.Database(str(db_path))
    if migrated:
        assert "service_kind" in _table_cols(db, "orders")
        assert "service_kind" in _table_cols(db, "products")
        assert "service_kind" not in _table_cols(db, "configs")
        assert "service_kind" not in _table_cols(db, "custom_configs")
    else:
        assert "service_kind" not in _table_cols(db, "products")
        assert "service_kind" not in _table_cols(db, "orders")

    db.add_or_update_user(BUYER, "buyer5101", "Buyer")
    db.add_or_update_user(OTHER, "other5102", "Other")
    db.add_or_update_user(RESELLER, "reseller5201", "Reseller")
    db.add_admin(STAFF_ADMIN, role="admin")
    db.add_admin(STAFF_MID, role="mid")

    sid = db.add_panel_server("Synthetic P14", "3xui", "https://panel.example.invalid", "synth-u", SECRET_PANEL_PASS)
    cat = db.add_category("Catalog P14")

    prod_leg = db.add_product(
        cat, "Legacy Auto Direct P14", 1000,
        is_auto_provision=1, auto_provision_volume_gb=20, provision_server_id=sid, duration_days=30,
    )
    prod_comp = db.add_product(
        cat, "Composite Auto Direct P14", 2000,
        is_auto_provision=1, auto_provision_volume_gb=50, provision_server_id=sid, duration_days=30,
    )
    prod_non_auto = db.add_product(cat, "Legacy Stock Only P14", 800, is_auto_provision=0, duration_days=30)
    if migrated:
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='legacy' WHERE id IN (?, ?)", (prod_leg, prod_non_auto))
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (prod_comp,))

    oid_leg = db.create_order(BUYER, prod_leg, 1000)
    oid_comp = db.create_order(BUYER, prod_comp, 2000)
    oid_other_leg = db.create_order(OTHER, prod_leg, 1000)
    if migrated:
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id IN (?, ?)", (oid_leg, oid_other_leg))
            conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (oid_comp,))
    else:
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved' WHERE id IN (?, ?, ?)", (oid_leg, oid_other_leg, oid_comp))

    cc_leg = db.add_custom_config(
        BUYER, sid, "p14_cc_leg", 10, 30, SECRET_SUB_URL + "-leg",
        order_id=oid_leg, expires_at="2030-01-01T00:00:00",
    )
    cc_comp = db.add_custom_config(
        BUYER, sid, "p14_cc_comp", 10, 30, SECRET_SUB_URL + "-comp",
        order_id=oid_comp, expires_at="2030-01-01T00:00:00",
    )

    db.add_configs(prod_leg, [SECRET_POOL_LINK + "-leg"])
    db.add_configs(prod_comp, [SECRET_POOL_LINK + "-comp"])
    with db._get_conn() as conn:
        cfg_leg = conn.execute("SELECT id FROM configs WHERE product_id=?", (prod_leg,)).fetchone()["id"]
        cfg_comp = conn.execute("SELECT id FROM configs WHERE product_id=?", (prod_comp,)).fetchone()["id"]
        conn.execute(
            "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=?, expires_at='2030-01-01T00:00:00' WHERE id=?",
            (BUYER, oid_leg, cfg_leg),
        )
        conn.execute(
            "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=?, expires_at='2030-01-01T00:00:00' WHERE id=?",
            (BUYER, oid_comp, cfg_comp),
        )
        conn.execute(
            "UPDATE users SET is_reseller=1, reseller_supply_model='fixed_product' WHERE telegram_id=?",
            (RESELLER,),
        )
        conn.execute(
            "INSERT INTO reseller_product_credit (reseller_id, product_id, qty_remaining) VALUES (?, ?, 5)",
            (RESELLER, prod_leg),
        )
        conn.execute(
            "INSERT INTO reseller_product_credit (reseller_id, product_id, qty_remaining) VALUES (?, ?, 3)",
            (RESELLER, prod_comp),
        )

    db.close()
    ids = {
        "sid": sid,
        "cat": cat,
        "prod_leg": prod_leg,
        "prod_comp": prod_comp,
        "prod_non_auto": prod_non_auto,
        "oid_leg": oid_leg,
        "oid_comp": oid_comp,
        "oid_other_leg": oid_other_leg,
        "cc_leg": cc_leg,
        "cc_comp": cc_comp,
        "cfg_leg": cfg_leg,
        "cfg_comp": cfg_comp,
    }
    return db_path, ids


@pytest.fixture(scope="module")
def p14_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p14_templates")
    p_v1, ids_v1 = _build_template(root / "v1", migrated=True)
    p_pre, ids_pre = _build_template(root / "pre", migrated=False)
    return {"v1": (p_v1, ids_v1), "pre": (p_pre, ids_pre)}


def _open_db(p14_templates, tmp_path: Path, monkeypatch, *, variant: str = "v1") -> SimpleNamespace:
    monkeypatch.setattr(database, "datetime", Clock)
    src, ids = p14_templates[variant]
    dst = tmp_path / f"case_{variant}.db"
    shutil.copyfile(src, dst)
    db = database.Database(str(dst))
    return SimpleNamespace(db=db, db_path=dst, **ids)


def _seed_provider_invoice(
    db: database.Database,
    provider: str,
    token: str,
    kind: str,
    ref_id: int,
    user_id: int,
    *,
    status: str,
    created: str,
    updated: str,
    expires: str,
) -> int:
    if provider == "crypto":
        iid = db.create_crypto_invoice(token, kind, ref_id, user_id, 900, 2.0, f"https://pay.example.invalid/{token}", "USDT_TRX")
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE crypto_invoices SET status=?, created_at=?, updated_at=?, expires_at=? WHERE id=?",
                (status, created, updated, expires, iid),
            )
    elif provider == "abangateway":
        iid = db.create_abangateway_invoice(token, kind, ref_id, user_id, 900, 9000, 9000, f"https://pay.example.invalid/{token}")
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE abangateway_invoices SET status=?, created_at=?, updated_at=?, expires_at=? WHERE id=?",
                (status, created, updated, expires, iid),
            )
    elif provider == "blupal":
        iid = db.create_blupal_invoice(token, kind, ref_id, user_id, 900, 9000, 9000, f"https://pay.example.invalid/{token}")
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE blupal_invoices SET status=?, created_at=?, updated_at=? WHERE id=?",
                (status, created, updated, iid),
            )
    elif provider == "noapay":
        iid = db.create_noapay_invoice(token, kind, ref_id, user_id, 900, 9, 950, f"https://pay.example.invalid/{token}")
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE noapay_invoices SET status=?, created_at=?, updated_at=? WHERE id=?",
                (status, created, updated, iid),
            )
    else:
        raise ValueError(provider)
    return iid


# ---------------------------------------------------------------------------
# Part (a): Bulk expiry/purge TOCTOU tests on P40/P42/P44/P46 (16 cases)
# ---------------------------------------------------------------------------

TOCTOU_PROVIDERS = ("crypto", "abangateway", "blupal", "noapay")
TOCTOU_OPS = ("expire", "purge")
TOCTOU_MODES = ("toctou_late_protected", "ordinary_static_only")
TOCTOU_CASES = [(p, op, m) for p in TOCTOU_PROVIDERS for op in TOCTOU_OPS for m in TOCTOU_MODES]


@pytest.mark.parametrize("provider,op,mode", TOCTOU_CASES, ids=[f"{p}-{op}-{m}" for p, op, m in TOCTOU_CASES])
def test_p14_provider_bulk_toctou(p14_templates, tmp_path, monkeypatch, caplog, provider, op, mode):
    c = _open_db(p14_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    table = f"{provider}_invoices"
    try:
        init_status = "expired" if op == "purge" else "pending"
        ordinary_elig = _seed_provider_invoice(
            db, provider, f"{SECRET_INVOICE_TOKEN}-ord-elig", "order", c.oid_other_leg, OTHER,
            status=init_status, created=OLD, updated=OLD, expires=OLD,
        )
        ordinary_inelig = _seed_provider_invoice(
            db, provider, f"{SECRET_INVOICE_TOKEN}-ord-keep", "order", c.oid_leg, BUYER,
            status="completed" if op == "expire" else init_status,
            created=FUTURE, updated=FUTURE, expires=FUTURE,
        )

        static_comp = None
        late_comp = None
        if mode == "toctou_late_protected":
            static_comp = _seed_provider_invoice(
                db, provider, f"{SECRET_INVOICE_TOKEN}-comp-static", "order", c.oid_comp, BUYER,
                status=init_status, created=OLD, updated=OLD, expires=OLD,
            )
            # Initially FUTURE so initial candidate enumeration does NOT include late_comp!
            late_comp = _seed_provider_invoice(
                db, provider, f"{SECRET_INVOICE_TOKEN}-comp-late", "order", c.oid_comp, BUYER,
                status=init_status, created=FUTURE, updated=FUTURE, expires=FUTURE,
            )

        before_all = dump(db)
        before_rows = _table_rows(db, table)
        injected = {"done": False, "locked": False}

        def _make_late_eligible():
            if injected["done"] or late_comp is None:
                return
            conn2 = sqlite3.connect(str(c.db_path), timeout=0.05)
            try:
                if provider in ("crypto", "abangateway"):
                    conn2.execute(
                        f"UPDATE {table} SET created_at=?, updated_at=?, expires_at=? WHERE id=?",
                        (OLD, OLD, OLD, late_comp),
                    )
                else:
                    conn2.execute(
                        f"UPDATE {table} SET created_at=?, updated_at=? WHERE id=?",
                        (OLD, OLD, late_comp),
                    )
                conn2.commit()
                injected["done"] = True
            except sqlite3.OperationalError:
                # An atomic BEGIN IMMEDIATE transaction blocked concurrent writes during the bulk op.
                injected["locked"] = True
            finally:
                conn2.close()

        if mode == "toctou_late_protected":
            real_get_conn = db._get_conn
            conn_exits = {"n": 0}

            class _ConnProxy:
                def __init__(self, inner):
                    self._inner = inner

                def execute(self, sql, *a, **kw):
                    res = self._inner.execute(sql, *a, **kw)
                    # If caller runs candidate SELECT on this table before bulk write, trigger interleave right after SELECT.
                    if (
                        not injected["done"]
                        and not injected["locked"]
                        and f"FROM {table}" in sql
                        and sql.lstrip().upper().startswith("SELECT")
                    ):
                        _make_late_eligible()
                    return res

                def __getattr__(self, attr):
                    return getattr(self._inner, attr)

            @contextmanager
            def hooked_get_conn():
                with real_get_conn() as inner:
                    yield _ConnProxy(inner)
                conn_exits["n"] += 1
                # Also inject right after the first connection context closes (classic two-conn TOCTOU gap).
                if conn_exits["n"] == 1 and not injected["done"] and not injected["locked"]:
                    _make_late_eligible()

            monkeypatch.setattr(db, "_get_conn", hooked_get_conn)

        caplog.set_level(logging.WARNING)
        fn_name = f"expire_stale_{provider}_invoices" if op == "expire" else f"purge_old_{provider}_invoices"
        if op == "expire":
            getattr(db, fn_name)()
        else:
            getattr(db, fn_name)(days=7)

        after_rows = _table_rows(db, table)
        assert _non_table(dump(db), table) == _non_table(before_all, table)
        assert after_rows[ordinary_inelig] == before_rows[ordinary_inelig], (
            f"p14 {fn_name} must preserve non-eligible ordinary invoice"
        )

        if op == "expire":
            assert after_rows[ordinary_elig]["status"] == "expired" and after_rows[ordinary_elig]["updated_at"] == NOW, (
                f"p14 {fn_name} must expire eligible ordinary invoice"
            )
        else:
            assert ordinary_elig not in after_rows, (
                f"p14 {fn_name} must purge eligible ordinary invoice"
            )

        if mode == "ordinary_static_only":
            assert "composite" not in caplog.text.lower(), (
                f"p14 {fn_name} must NOT emit composite diagnostic when no composite row was excluded"
            )
            return

        # Protected static_comp MUST be completely untouched (status, updated_at, existence).
        assert static_comp in after_rows and after_rows[static_comp] == before_rows[static_comp], (
            f"p14 {fn_name} must protect static eligible composite invoice"
        )
        # Protected late_comp (made eligible between candidate read and bulk write!) MUST remain untouched!
        assert late_comp in after_rows, (
            f"p14 {fn_name} TOCTOU: newly-eligible protected composite invoice must NOT be deleted"
        )
        expected_late = dict(before_rows[late_comp])
        if injected["done"]:
            expected_late["created_at"] = OLD
            expected_late["updated_at"] = OLD
            if provider in ("crypto", "abangateway"):
                expected_late["expires_at"] = OLD
        assert after_rows[late_comp] == expected_late, (
            f"p14 {fn_name} TOCTOU: newly-eligible protected composite invoice must keep unchanged status, updated_at, and existence"
        )
        assert "composite" in caplog.text.lower(), (
            f"p14 {fn_name} must emit sanitized composite exclusion diagnostic"
        )
        assert SECRET_INVOICE_TOKEN not in caplog.text and SECRET_PANEL_PASS not in caplog.text
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Part (b1): Telegram mixed-list sanitized exclusion diagnostics (14 cases)
# ---------------------------------------------------------------------------

TG_DIAG_CALLERS = (
    "show_my_orders_list",
    "cb_account_orders",
    "cb_my_orders_back",
    "cb_service_renew_start",
    "reseller_panel_open",
    "resreq_ask_supply_product",
    "cb_admin_random_cfg",
)
DIAG_MODES = ("mixed", "legacy_only")
TG_DIAG_CASES = [(caller, mode) for caller in TG_DIAG_CALLERS for mode in DIAG_MODES]


@pytest.mark.parametrize("caller,mode", TG_DIAG_CASES, ids=[f"{c}-{m}" for c, m in TG_DIAG_CASES])
def test_p14_telegram_mixed_list_diagnostics(p14_templates, tmp_path, monkeypatch, caplog, caller, mode):
    c = _open_db(p14_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        if mode == "legacy_only":
            # Remove composite records so list contains ONLY legacy items!
            with db._get_conn() as conn:
                conn.execute("DELETE FROM reseller_product_credit WHERE product_id=?", (c.prod_comp,))
                conn.execute("DELETE FROM custom_configs WHERE id=?", (c.cc_comp,))
                conn.execute("DELETE FROM configs WHERE id=?", (c.cfg_comp,))
                conn.execute("DELETE FROM orders WHERE id=?", (c.oid_comp,))
                conn.execute("DELETE FROM products WHERE id=?", (c.prod_comp,))

        caplog.set_level(logging.WARNING)
        events = []

        class ObsMessage(FakeMessage):
            async def edit_text(self, text, **kw):
                events.append(("edit", text, _flat_callbacks(kw.get("reply_markup"))))
                return await super().edit_text(text, **kw)

            async def answer(self, text, **kw):
                events.append(("answer_msg", text, _flat_callbacks(kw.get("reply_markup"))))
                return await super().answer(text, **kw)

        class ObsCall(FakeCallbackQuery):
            async def answer(self, text=None, show_alert=None, **kw):
                if kw.get("reply_markup") is not None:
                    events.append(("answer_msg", text, _flat_callbacks(kw.get("reply_markup"))))
                else:
                    events.append(("cb_answer", text, show_alert))
                return await super().answer(text, show_alert, **kw)

        log = TelegramLog()

        if caller in ("show_my_orders_list", "cb_account_orders", "cb_my_orders_back"):
            router = handlers_user.create_user_router(db, is_main_bot=True)
            if caller == "cb_account_orders":
                cb_data, fn_name = "acct:orders", "cb_account_orders"
            elif caller == "cb_my_orders_back":
                cb_data, fn_name = "mo_back", "cb_my_orders_back"
            else:
                # Triggers _show_my_orders_list directly via missing-item fallback in cb_my_orders_view
                cb_data, fn_name = "mo_v:x99999", "cb_my_orders_view"
            call = ObsCall(log, FakeUser(BUYER), cb_data, ObsMessage(log, BUYER))

            async def invoke():
                h, = [h for h in router.callback_query.handlers if h.callback.__name__ == fn_name]
                ok, _ = await h.check(call)
                assert ok
                await h.callback(call)

            asyncio.run(invoke())
            renders = [e for e in events if e[0] in ("edit", "answer_msg")]
            assert len(renders) == 1, f"p14 {caller} must render my-orders list"
            cbs = renders[0][2]
            assert f"mo_v:x{c.cc_leg}" in cbs and f"mo_v:c{c.cfg_leg}" in cbs, (
                f"p14 {caller} must retain permitted legacy services in list"
            )
            if mode == "mixed":
                assert f"mo_v:x{c.cc_comp}" not in cbs and f"mo_v:c{c.cfg_comp}" not in cbs, (
                    f"p14 {caller} must exclude composite services from mixed list"
                )
                assert "composite" in caplog.text.lower(), (
                    f"p14 {caller} must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    f"p14 {caller} must NOT emit composite diagnostic on legacy_only list"
                )

        elif caller == "cb_service_renew_start":
            router = handlers_user.create_user_router(db, is_main_bot=True)
            call = ObsCall(log, FakeUser(BUYER), f"svc_renew:full:x{c.cc_leg}", ObsMessage(log, BUYER))
            state = _make_state(BUYER, BUYER)

            async def invoke():
                h, = [h for h in router.callback_query.handlers if h.callback.__name__ == "cb_service_renew_start"]
                ok, _ = await h.check(call)
                assert ok
                await h.callback(call, state)

            asyncio.run(invoke())
            renders = [e for e in events if e[0] in ("edit", "answer_msg")]
            assert len(renders) == 1, "p14 cb_service_renew_start must render renewal plans list"
            cbs = renders[0][2]
            assert any(cb.endswith(f":{c.prod_leg}") or f":{c.prod_leg}:" in cb for cb in cbs), (
                "p14 cb_service_renew_start must retain legacy renewal plan button"
            )
            if mode == "mixed":
                assert not any(cb.endswith(f":{c.prod_comp}") or f":{c.prod_comp}:" in cb for cb in cbs), (
                    "p14 cb_service_renew_start must exclude composite renewal plan button"
                )
                assert "composite" in caplog.text.lower(), (
                    "p14 cb_service_renew_start must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 cb_service_renew_start must NOT emit composite diagnostic on legacy_only list"
                )

        elif caller == "reseller_panel_open":
            router = handlers_user.create_user_router(db, is_main_bot=True)
            msg = ObsMessage(log, RESELLER, from_user=FakeUser(RESELLER), text="🧑‍💼 پنل نمایندگی")
            state = _make_state(RESELLER, RESELLER)

            async def invoke():
                h, = [h for h in router.message.handlers if h.callback.__name__ == "reseller_panel_open"]
                ok, _ = await h.check(msg)
                assert ok
                await h.callback(msg, state)

            asyncio.run(invoke())
            renders = [e for e in events if e[0] == "answer_msg"]
            assert len(renders) == 1
            text_out, cbs = renders[0][1], renders[0][2]
            assert f"reseller_fixed:{c.prod_leg}" in cbs and "Legacy Auto Direct P14" in text_out, (
                "p14 reseller_panel_open must retain permitted legacy fixed-product inventory"
            )
            if mode == "mixed":
                assert f"reseller_fixed:{c.prod_comp}" not in cbs and "Composite Auto Direct P14" not in text_out, (
                    "p14 reseller_panel_open must exclude composite fixed-product inventory"
                )
                assert "composite" in caplog.text.lower(), (
                    "p14 reseller_panel_open must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 reseller_panel_open must NOT emit composite diagnostic on legacy_only inventory"
                )

        elif caller == "resreq_ask_supply_product":
            router = handlers_user.create_user_router(db, is_main_bot=True)
            call = ObsCall(log, FakeUser(BUYER), "resreq_supply:fixed_product", ObsMessage(log, BUYER))
            call.bot = RecordingBot(log)
            state = _make_state(BUYER, BUYER)

            async def invoke():
                await state.set_state(handlers_user.ResellerRequestFlow.waiting_supply_model)
                h, = [h for h in router.callback_query.handlers if h.callback.__name__ == "reseller_request_supply_model"]
                await h.callback(call, state)

            asyncio.run(invoke())
            renders = [e for e in events if e[0] in ("edit", "answer_msg")]
            assert len(renders) == 1, "p14 _resreq_ask_supply_product must retain legacy fixed-supply product button"
            cbs = renders[0][2]
            assert f"resreq_supplyprod:{c.prod_leg}" in cbs, (
                "p14 _resreq_ask_supply_product must retain legacy fixed-supply product button"
            )
            if mode == "mixed":
                assert f"resreq_supplyprod:{c.prod_comp}" not in cbs, (
                    "p14 _resreq_ask_supply_product must exclude composite fixed-supply product button"
                )
                assert "composite" in caplog.text.lower(), (
                    "p14 _resreq_ask_supply_product must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 _resreq_ask_supply_product must NOT emit composite diagnostic on legacy_only catalog"
                )

        else:
            # cb_admin_random_cfg (handlers_admin.py:1337)
            router = handlers_admin.create_admin_router(db, is_main_bot=True)
            call = ObsCall(log, FakeUser(OWNER), "adm_random_cfg", ObsMessage(log, OWNER))

            async def invoke():
                h, = [h for h in router.callback_query.handlers if h.callback.__name__ == "cb_admin_random_cfg"]
                ok, _ = await h.check(call)
                assert ok
                await h.callback(call)

            asyncio.run(invoke())
            renders = [e for e in events if e[0] in ("edit", "answer_msg")]
            assert len(renders) == 1, "p14 cb_admin_random_cfg must render product list"
            cbs = renders[0][2]
            assert f"adm_randomcfg_prod:{c.prod_leg}" in cbs, (
                "p14 cb_admin_random_cfg must retain legacy product button"
            )
            if mode == "mixed":
                assert f"adm_randomcfg_prod:{c.prod_comp}" not in cbs, (
                    "p14 cb_admin_random_cfg must exclude composite product button"
                )
                assert "composite" in caplog.text.lower(), (
                    "p14 cb_admin_random_cfg must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 cb_admin_random_cfg must NOT emit composite diagnostic on legacy_only catalog"
                )

        # Sanitization check across ALL 7 callers: ZERO secrets in diagnostics or rendered text!
        combined = caplog.text + str(events)
        assert all(
            s not in combined
            for s in (SECRET_SUB_URL, SECRET_POOL_LINK, SECRET_PANEL_PASS)
        ), f"p14 {caller} exclusion diagnostic must remain sanitized (zero secrets)"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Part (b2): Extra-gateway SQL sanitized exclusion diagnostics (8 cases)
# ---------------------------------------------------------------------------

EXTRA_OPS = ("list_extra", "list_open_extra", "expire_stale_extra", "purge_old_extra")
EXTRA_CASES = [(op, mode) for op in EXTRA_OPS for mode in DIAG_MODES]


@pytest.mark.parametrize("op,mode", EXTRA_CASES, ids=[f"{op}-{m}" for op, m in EXTRA_CASES])
def test_p14_extra_gateway_sql_diagnostics(p14_templates, tmp_path, monkeypatch, caplog, op, mode):
    c = _open_db(p14_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        init_status = "expired" if op == "purge_old_extra" else "pending"
        leg_iid = db.create_extra_invoice(
            "zarinpal", "order", c.oid_leg, BUYER, 1000,
            remote_id=SECRET_EXTRA_REMOTE + "-leg", order_number=SECRET_EXTRA_ORDER + "-leg", meta={},
        )
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE extra_gateway_invoices SET status=?, created_at=?, updated_at=? WHERE id=?",
                (init_status, OLD_SPACE, OLD, leg_iid),
            )

        comp_iid = None
        if mode == "mixed":
            comp_iid = db.create_extra_invoice(
                "zarinpal", "order", c.oid_comp, BUYER, 2000,
                remote_id=SECRET_EXTRA_REMOTE + "-comp", order_number=SECRET_EXTRA_ORDER + "-comp", meta={},
            )
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE extra_gateway_invoices SET status=?, created_at=?, updated_at=? WHERE id=?",
                    (init_status, OLD_SPACE, OLD, comp_iid),
                )

        before_rows = _table_rows(db, "extra_gateway_invoices")
        caplog.set_level(logging.WARNING)

        if op == "list_extra":
            rows = db.list_extra_invoices(limit=50)
            row_ids = [r["id"] for r in rows]
            assert leg_iid in row_ids, "p14 list_extra_invoices must return legacy invoice"
            if mode == "mixed":
                assert comp_iid not in row_ids, "p14 list_extra_invoices must exclude composite invoice"
                assert "composite" in caplog.text.lower(), (
                    "p14 list_extra_invoices must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 list_extra_invoices must NOT emit composite diagnostic on legacy_only rows"
                )
        elif op == "list_open_extra":
            rows = db.list_open_extra_invoices(limit=100)
            row_ids = [r["id"] for r in rows]
            assert leg_iid in row_ids, "p14 list_open_extra_invoices must return legacy open invoice"
            if mode == "mixed":
                assert comp_iid not in row_ids, "p14 list_open_extra_invoices must exclude composite open invoice"
                assert "composite" in caplog.text.lower(), (
                    "p14 list_open_extra_invoices must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 list_open_extra_invoices must NOT emit composite diagnostic on legacy_only rows"
                )
        elif op == "expire_stale_extra":
            db.expire_stale_extra_invoices()
            after_rows = _table_rows(db, "extra_gateway_invoices")
            assert after_rows[leg_iid]["status"] == "expired", "p14 expire_stale_extra_invoices must expire legacy row"
            if mode == "mixed":
                assert after_rows[comp_iid] == before_rows[comp_iid], (
                    "p14 expire_stale_extra_invoices must protect composite row"
                )
                assert "composite" in caplog.text.lower(), (
                    "p14 expire_stale_extra_invoices must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 expire_stale_extra_invoices must NOT emit composite diagnostic on legacy_only rows"
                )
        else:
            db.purge_old_extra_invoices(days=7)
            after_rows = _table_rows(db, "extra_gateway_invoices")
            assert leg_iid not in after_rows, "p14 purge_old_extra_invoices must purge legacy row"
            if mode == "mixed":
                assert after_rows.get(comp_iid) == before_rows[comp_iid], (
                    "p14 purge_old_extra_invoices must protect composite row"
                )
                assert "composite" in caplog.text.lower(), (
                    "p14 purge_old_extra_invoices must emit explicit sanitized composite exclusion diagnostic"
                )
            else:
                assert "composite" not in caplog.text.lower(), (
                    "p14 purge_old_extra_invoices must NOT emit composite diagnostic on legacy_only rows"
                )

        assert all(
            s not in caplog.text
            for s in (SECRET_EXTRA_REMOTE, SECRET_EXTRA_ORDER, SECRET_PANEL_PASS)
        ), f"p14 {op} exclusion diagnostic must remain sanitized (zero secrets)"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Part (c): Referral free-config reward product configuration hooks (12 cases)
#           handlers_admin.py:3446-3469
# ---------------------------------------------------------------------------

REF_MENU_MODES = (
    "mixed_owner",
    "mixed_staff_admin",
    "only_composite_owner",
    "legacy_only_owner",
    "mid_denied",
    "premigration_owner",
)


@pytest.mark.parametrize("mode", REF_MENU_MODES)
def test_p14_referral_freeconfig_product_menu(p14_templates, tmp_path, monkeypatch, caplog, mode):
    variant = "pre" if mode == "premigration_owner" else "v1"
    c = _open_db(p14_templates, tmp_path, monkeypatch, variant=variant)
    db = c.db
    try:
        if mode == "only_composite_owner":
            with db._get_conn() as conn:
                conn.execute("DELETE FROM products WHERE id IN (?, ?)", (c.prod_leg, c.prod_non_auto))
        elif mode == "legacy_only_owner":
            with db._get_conn() as conn:
                conn.execute("DELETE FROM products WHERE id=?", (c.prod_comp,))

        actor_id = STAFF_MID if mode == "mid_denied" else STAFF_ADMIN if mode == "mixed_staff_admin" else OWNER
        caplog.set_level(logging.WARNING)
        events = []

        class ObsMessage(FakeMessage):
            async def edit_text(self, text, **kw):
                events.append(("edit", text, _flat_callbacks(kw.get("reply_markup"))))
                return await super().edit_text(text, **kw)

            async def answer(self, text, **kw):
                events.append(("answer_msg", text, _flat_callbacks(kw.get("reply_markup"))))
                return await super().answer(text, **kw)

        class ObsCall(FakeCallbackQuery):
            async def answer(self, text=None, show_alert=None, **kw):
                if kw.get("reply_markup") is not None:
                    events.append(("answer_msg", text, _flat_callbacks(kw.get("reply_markup"))))
                else:
                    events.append(("cb_answer", text, show_alert))
                return await super().answer(text, show_alert, **kw)

        log = TelegramLog()
        call = ObsCall(log, FakeUser(actor_id), "adm_referral_freeconfig_product", ObsMessage(log, actor_id))

        async def invoke():
            router = handlers_admin.create_admin_router(db, is_main_bot=True)
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == "cb_admin_referral_freeconfig_product"]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call)

        asyncio.run(invoke())

        if mode == "mid_denied":
            renders = [e for e in events if e[0] in ("edit", "answer_msg")]
            assert renders == [], "p14 cb_admin_referral_freeconfig_product must deny mid staff"
            assert any(e[0] == "cb_answer" and e[2] is True for e in events)
            return

        if mode == "only_composite_owner":
            renders = [e for e in events if e[0] in ("edit", "answer_msg")]
            assert renders == [], (
                "p14 cb_admin_referral_freeconfig_product must refuse only-composite catalog before replace_admin_view"
            )
            answers = [e for e in events if e[0] == "cb_answer"]
            assert len(answers) == 1 and answers[0][2] is True and "composite" in (answers[0][1] or "").lower(), (
                "p14 cb_admin_referral_freeconfig_product must return explicit composite alert on only-composite catalog"
            )
            return

        renders = [e for e in events if e[0] in ("edit", "answer_msg")]
        assert len(renders) == 1
        cbs = renders[0][2]
        assert f"adm_referral_freeconfig_setprod:{c.prod_leg}" in cbs, (
            f"p14 cb_admin_referral_freeconfig_product ({mode}) must retain legacy product button"
        )
        if mode in ("mixed_owner", "mixed_staff_admin"):
            assert f"adm_referral_freeconfig_setprod:{c.prod_comp}" not in cbs, (
                f"p14 cb_admin_referral_freeconfig_product ({mode}) must exclude composite product button"
            )
            assert "composite" in caplog.text.lower(), (
                f"p14 cb_admin_referral_freeconfig_product ({mode}) must emit sanitized composite exclusion diagnostic"
            )
            assert SECRET_PANEL_PASS not in caplog.text
        else:
            assert "composite" not in caplog.text.lower(), (
                f"p14 cb_admin_referral_freeconfig_product ({mode}) must NOT emit composite diagnostic"
            )
    finally:
        db.close()


REF_SETPROD_MODES = (
    "composite_owner",
    "composite_staff_admin",
    "legacy_auto_owner",
    "legacy_non_auto_owner",
    "mid_denied",
    "premigration_owner",
)


@pytest.mark.parametrize("mode", REF_SETPROD_MODES)
def test_p14_referral_freeconfig_setprod(p14_templates, tmp_path, monkeypatch, caplog, mode):
    variant = "pre" if mode == "premigration_owner" else "v1"
    c = _open_db(p14_templates, tmp_path, monkeypatch, variant=variant)
    db = c.db
    try:
        db.set_setting("referral_free_config_product_id", "0")
        if mode in ("composite_owner", "composite_staff_admin"):
            target_pid = c.prod_comp
        elif mode == "legacy_non_auto_owner":
            target_pid = c.prod_non_auto
        else:
            target_pid = c.prod_leg

        actor_id = STAFF_MID if mode == "mid_denied" else STAFF_ADMIN if mode == "composite_staff_admin" else OWNER
        events = []

        orig_set = db.set_setting

        def obs_set(k, v):
            events.append(("set_setting", k, v))
            return orig_set(k, v)

        monkeypatch.setattr(db, "set_setting", obs_set)

        class ObsMessage(FakeMessage):
            async def edit_text(self, text, **kw):
                events.append(("edit", text))
                return await super().edit_text(text, **kw)

        class ObsCall(FakeCallbackQuery):
            async def answer(self, text=None, show_alert=None, **kw):
                if kw.get("reply_markup") is not None:
                    events.append(("answer_msg", text, _flat_callbacks(kw.get("reply_markup"))))
                else:
                    events.append(("cb_answer", text, show_alert))
                return await super().answer(text, show_alert, **kw)

        before = dump(db)
        log = TelegramLog()
        call = ObsCall(log, FakeUser(actor_id), f"adm_referral_freeconfig_setprod:{target_pid}", ObsMessage(log, actor_id))

        async def invoke():
            router = handlers_admin.create_admin_router(db, is_main_bot=True)
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == "cb_admin_referral_freeconfig_setprod"]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call)

        asyncio.run(invoke())

        if mode in ("composite_owner", "composite_staff_admin"):
            assert not any(e[0] in ("set_setting", "edit") for e in events) and dump(db) == before, (
                f"p14 cb_admin_referral_freeconfig_setprod ({mode}) must refuse composite product before set_setting/edit"
            )
            answers = [e for e in events if e[0] == "cb_answer"]
            assert len(answers) == 1 and answers[0][2] is True and "composite" in (answers[0][1] or "").lower(), (
                f"p14 cb_admin_referral_freeconfig_setprod ({mode}) must return explicit composite alert"
            )
            assert db.get_setting("referral_free_config_product_id") == "0"
            assert SECRET_PANEL_PASS not in str(events) + caplog.text
            return

        if mode == "mid_denied":
            assert not any(e[0] in ("set_setting", "edit") for e in events) and dump(db) == before, (
                "p14 cb_admin_referral_freeconfig_setprod must deny mid staff before set_setting"
            )
            return

        if mode == "legacy_non_auto_owner":
            assert not any(e[0] == "set_setting" for e in events) and dump(db) == before
            answers = [e for e in events if e[0] == "cb_answer"]
            assert len(answers) == 1 and answers[0][2] is True and "composite" not in (answers[0][1] or "").lower()
            return

        assert ("set_setting", "referral_free_config_product_id", str(target_pid)) in events, (
            f"p14 cb_admin_referral_freeconfig_setprod ({mode}) must persist permitted legacy product"
        )
        assert db.get_setting("referral_free_config_product_id") == str(target_pid)
    finally:
        db.close()
