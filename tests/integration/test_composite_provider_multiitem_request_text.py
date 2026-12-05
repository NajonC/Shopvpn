"""T050-CG-P12: Provider multi-item request_text guards across all 37 _p34_blocked_invoice callers (T050 / T052).

Closes Astra findings.tsv:103-139 and Neon Gap 7 across ALL 37 callers:
- User Telegram status callbacks (4):
  handlers_user.py:334 cb_check_card_auto
  handlers_user.py:923 cb_check_abangateway
  handlers_user.py:960 cb_check_blupal
  handlers_user.py:997 cb_check_noapay
- Admin Telegram check callbacks (3):
  handlers_admin.py:2194 cb_check_abangateway_invoice
  handlers_admin.py:2370 cb_check_blupal_invoice
  handlers_admin.py:2563 cb_check_noapay_invoice
- Mini App signed webhooks, IPN, status & custom return (6):
  miniapp/server.py:2611 api_nowpayments_ipn
  miniapp/server.py:2636 api_noapay_webhook
  miniapp/server.py:3351 api_sms_forwarder_webhook
  miniapp/server.py:3340 api_card_auto_invoice_status
  miniapp/server.py:3224 api_custom_gateway_webhook
  miniapp/server.py:3397 api_custom_gateway_return
- Provider DB maintenance (12 across crypto, abangateway, blupal, noapay):
  database.py:5126,5138,5143,5205,5215,5220,5293,5304,5309,5371,5382,5387
- Admin Telegram list/view/cancel callbacks (12 across crypto, abangateway, blupal, noapay):
  handlers_admin.py:2039,2056,2101,2135,2152,2223,2312,2329,2399,2503,2520,2592

All tests run on real composite.migrations.migrate v1 schemas and optional
reseller_requests.service_kind schemas with ZERO DB row-reader monkeypatching.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
import hashlib
import hmac
import importlib
import json
import logging
from pathlib import Path
import shutil
from types import SimpleNamespace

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

from composite import migrations
import database
import handlers_admin
import handlers_user
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _init_data, _load_miniapp
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_card_status_guards import REVIEW

OWNER = 9001
BUYER = 5101
OTHER = 5102

MODES = (
    "secondary_composite",
    "request_only_composite",
    "multi_legacy",
    "wallet_collision",
    "nonfixed_secondary",
)
BLOCKED_MODES = {"secondary_composite", "request_only_composite"}

USER_CHECK_PROGRESS = "در حال بررسی وضعیت پرداخت..."
ADMIN_CHECK_PROGRESS = "در حال بررسی..."
USER_PENDING_TEXT = "⏳ هنوز واریزی برای این فاکتور تایید نشده. کمی صبر کن و دوباره بررسی کن."
ADMIN_PENDING_TEXT = "⏳ هنوز واریزی برای این فاکتور تایید نشده."
CANCEL_OK_TEXT = "✅ فاکتور لغو و حذف شد."

SECRET_WEBHOOK = "p12-synthetic-webhook-secret"
SECRET_API_KEY = "p12-synthetic-api-key"
SECRET_SMS_TOKEN = "p12-synthetic-sms-token"


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 4, 12, 0, 0)


NOW = Clock.utcnow().isoformat()
OLD = "2026-11-01T00:00:00"
FUTURE = "2027-01-01T00:00:00"


def _table_cols(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _compact_text(note: str, items: list[dict[str, int]]) -> str:
    """Exact compact producer format from admin_panel/server.py:4687."""
    return f"{note} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"


def _build_template(tpl_dir: Path, *, add_resreq_kind: bool) -> tuple[Path, dict]:
    tpl_dir.mkdir(parents=True, exist_ok=True)
    db_path = tpl_dir / "template.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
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
        expected_release="001-composite-subscriptions-p12",
    )
    db = database.Database(str(db_path))
    assert "service_kind" in _table_cols(db, "products")
    assert "service_kind" in _table_cols(db, "orders")
    assert "service_kind" not in _table_cols(db, "reseller_requests")
    if add_resreq_kind:
        with db._get_conn() as conn:
            conn.execute("ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT")
        assert "service_kind" in _table_cols(db, "reseller_requests")

    db.add_or_update_user(BUYER, "buyer5101", "Buyer")
    db.add_or_update_user(OTHER, "other5102", "Other")
    cat = db.add_category("Supply P12")
    p_primary = db.add_product(cat, "Primary Legacy P12", 900)
    p_secondary = db.add_product(cat, "Secondary P12", 900)
    p_leg2 = db.add_product(cat, "Secondary Legacy P12", 900)
    p_other = db.add_product(cat, "Other P12", 900)

    db.create_reseller_request(BUYER, 10, "Unrelated nonfixed")
    rid = db.create_reseller_request(
        BUYER,
        0,
        _compact_text(
            "Selected multi-item fixed",
            [{"product_id": p_primary, "quantity": 2}, {"product_id": p_secondary, "quantity": 4}],
        ),
        supply_model="fixed_product",
        supply_product_id=p_primary,
        supply_qty=2,
        bot_choice="none",
    )
    rid_allowed = db.create_reseller_request(
        OTHER,
        0,
        _compact_text(
            "Allowed multi-item fixed",
            [{"product_id": p_primary, "quantity": 1}, {"product_id": p_leg2, "quantity": 3}],
        ),
        supply_model="fixed_product",
        supply_product_id=p_primary,
        supply_qty=1,
        bot_choice="none",
    )
    rid_unrelated = db.create_reseller_request(
        OTHER,
        0,
        _compact_text(
            "Unrelated multi-item fixed",
            [{"product_id": p_primary, "quantity": 1}, {"product_id": p_other, "quantity": 2}],
        ),
        supply_model="fixed_product",
        supply_product_id=p_primary,
        supply_qty=1,
        bot_choice="none",
    )

    # Align order.id == rid and topup.id == rid for numeric collision testing.
    db.create_order(BUYER, p_primary, 900)
    assert db.create_order(BUYER, p_primary, 900) == rid
    db.create_topup(BUYER, 321)
    assert db.create_topup(BUYER, 321) == rid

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
def p12_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p12_templates")
    return {
        "migrated_v1": _build_template(root / "migrated_v1", add_resreq_kind=False),
        "migrated_resreq": _build_template(root / "migrated_resreq", add_resreq_kind=True),
    }


def _open_case(p12_templates, tmp_path: Path, monkeypatch, mode: str) -> SimpleNamespace:
    monkeypatch.setattr(database, "datetime", Clock)
    tpl_key = "migrated_resreq" if mode in {"request_only_composite", "multi_legacy"} else "migrated_v1"
    tpl_path, ids = p12_templates[tpl_key]
    db_path = tmp_path / f"{mode}.db"
    shutil.copyfile(tpl_path, db_path)
    db = database.Database(str(db_path))

    if mode == "secondary_composite":
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (ids["p_secondary"],))
    elif mode == "request_only_composite":
        with db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?", (ids["rid"],))
            conn.execute("UPDATE reseller_requests SET service_kind='legacy' WHERE id!=?", (ids["rid"],))
    elif mode == "multi_legacy":
        leg_text = _compact_text(
            "Selected multi-item legacy",
            [{"product_id": ids["p_primary"], "quantity": 2}, {"product_id": ids["p_leg2"], "quantity": 4}],
        )
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE reseller_requests SET request_text=?, service_kind='legacy' WHERE id=?",
                (leg_text, ids["rid"]),
            )
            conn.execute("UPDATE reseller_requests SET service_kind='legacy' WHERE id!=?", (ids["rid"],))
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


def _seed_provider_invoice(
    db: database.Database,
    provider: str,
    token: str,
    kind: str,
    ref_id: int,
    user_id: int,
    status: str = "pending",
    created: str = OLD,
    updated: str | None = OLD,
    expires: str | None = OLD,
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


def _seed_decoy_id_100(db: database.Database, provider: str):
    """Ensure subsequent auto-increment invoice IDs stay > 100 and never alias ref_id."""
    if provider == "crypto":
        sql = (
            "INSERT INTO crypto_invoices(id,txn_id,kind,ref_id,user_id,amount_toman,source_amount_usd,"
            "status,expires_at,created_at,updated_at) VALUES(100,'decoy','wallet_topup',999,?,17,0.2,'new',?,?,?)"
        )
        params = (OTHER, FUTURE, NOW, NOW)
    elif provider == "abangateway":
        sql = (
            "INSERT INTO abangateway_invoices(id,invoice_id,kind,ref_id,user_id,amount_toman,amount_rial,"
            "status,expires_at,created_at,updated_at) VALUES(100,'decoy','wallet_topup',999,?,17,170,'new',?,?,?)"
        )
        params = (OTHER, FUTURE, NOW, NOW)
    elif provider == "blupal":
        sql = (
            "INSERT INTO blupal_invoices(id,invoice_id,kind,ref_id,user_id,amount_toman,amount_rial,"
            "status,created_at,updated_at) VALUES(100,'decoy','wallet_topup',999,?,17,170,'new',?,?)"
        )
        params = (OTHER, NOW, NOW)
    elif provider == "noapay":
        sql = (
            "INSERT INTO noapay_invoices(id,invoice_token,kind,ref_id,user_id,amount_toman,stars_count,"
            "status,created_at,updated_at) VALUES(100,'decoy','wallet_topup',999,?,17,1,'new',?,?)"
        )
        params = (OTHER, NOW, NOW)
    else:
        raise ValueError(provider)
    with db._get_conn() as conn:
        conn.execute(sql, params)


# ---------------------------------------------------------------------------
# 1. User card-auto status callback (handlers_user.py:334) — 5 cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_p12_user_card_auto_multiitem(p12_templates, tmp_path, monkeypatch, caplog, mode):
    c = _open_case(p12_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        card = db.create_card_to_card_card("SYNTHETIC-P12-CARD", "Holder", "Bank")
        db.create_card_to_card_invoice(card, "wallet_topup", 999, OTHER, 150, 151, FUTURE)
        sibling = db.create_card_to_card_invoice(card, "wallet_topup", c.rid, OTHER, 200, 201, "2000-01-01")
        iid = db.create_card_to_card_invoice(card, c.kind, c.rid, BUYER, 900, 901, "2000-01-01")
        assert iid != c.rid

        before = dump(db)
        before_rows = _table_rows(db, "card_to_card_invoices")
        events = []

        real_expire = db.expire_stale_card_to_card_invoices

        def observed_expire():
            events.append(("expire", _table_rows(db, "card_to_card_invoices")))
            return real_expire()

        monkeypatch.setattr(db, "expire_stale_card_to_card_invoices", observed_expire)

        class Call(FakeCallbackQuery):
            async def answer(self, text=None, show_alert=None, **kw):
                events.append(("answer", self.from_user.id, text, show_alert))
                return await super().answer(text, show_alert, **kw)

        log = TelegramLog()
        call = Call(log, FakeUser(BUYER), f"check_c2c:{iid}", FakeMessage(log, BUYER))

        async def invoke():
            router = handlers_user.create_user_router(db, is_main_bot=True)
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == "cb_check_card_auto"]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call)

        asyncio.run(invoke())

        if c.blocked:
            assert dump(db) == before and not any(e[0] == "expire" for e in events), (
                "p12 cb_check_card_auto must refuse multi-item/request composite before global stale expiry"
            )
            assert events == [("answer", BUYER, "composite_unsupported", True)], (
                "p12 cb_check_card_auto explicit composite refusal"
            )
            assert "SYNTHETIC-P12-CARD" not in str(log.events) + caplog.text
            return

        expected = {k: dict(v) for k, v in before_rows.items()}
        expected[sibling].update(status="manual_review", updated_at=NOW)
        expected[iid].update(status="manual_review", updated_at=NOW)
        assert _table_rows(db, "card_to_card_invoices") == expected, "p12 cb_check_card_auto allowed expiry preserved"
        assert [e[0] for e in events] == ["expire", "answer"]
        assert events[-1] == ("answer", BUYER, REVIEW, True)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. User provider check callbacks (handlers_user.py:923,960,997) — 15 cases
# ---------------------------------------------------------------------------

USER_PROVIDERS = ("abangateway", "blupal", "noapay")
USER_PROVIDER_CASES = [(p, m) for p in USER_PROVIDERS for m in MODES]


@pytest.mark.parametrize("provider,mode", USER_PROVIDER_CASES, ids=[f"{p}-{m}" for p, m in USER_PROVIDER_CASES])
def test_p12_user_provider_check_multiitem(p12_templates, tmp_path, monkeypatch, caplog, provider, mode):
    c = _open_case(p12_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        payment = importlib.import_module(f"{provider}_payment")
        client = importlib.import_module(f"{provider}_client")
        db.set_setting(f"{provider}_api_key", SECRET_API_KEY)
        _seed_decoy_id_100(db, provider)

        iid = _seed_provider_invoice(db, provider, "p12-user-token", c.kind, c.rid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
        assert iid != c.rid
        before = dump(db)
        events = []

        paid = c.blocked or mode == "wallet_collision"
        remote_status = (
            ("completed" if provider == "noapay" else "PAID" if provider == "blupal" else "paid")
            if paid
            else ("NEW" if provider == "blupal" else "new")
        )

        async def fake_remote(key, ext):
            events.append(("remote", key, ext))
            return {"status": remote_status}

        async def fake_verify_inv(key, ext):
            events.append(("provider_verify", key, ext))

        monkeypatch.setattr(client, "get_invoice", fake_remote)
        if provider == "abangateway":
            monkeypatch.setattr(client, "verify_invoice", fake_verify_inv)

        orig_tvf = payment.try_verify_and_finalize

        async def observed_tvf(d, row):
            events.append(("verify", d is db, dict(row)))
            return await orig_tvf(d, row)

        monkeypatch.setattr(payment, "try_verify_and_finalize", observed_tvf)

        log = TelegramLog()
        bot = SimpleNamespace()

        class Message(FakeMessage):
            async def answer(self, text=None, **kw):
                events.append(("message", self.chat.id, text))
                return await super().answer(text, **kw)

        class Call(FakeCallbackQuery):
            async def answer(self, text=None, show_alert=None, **kw):
                events.append(("answer", self.from_user.id, text, show_alert))
                return await super().answer(text, show_alert, **kw)

        prefix = "check_aban" if provider == "abangateway" else f"check_{provider}"
        call = Call(log, FakeUser(BUYER), f"{prefix}:{iid}", Message(log, BUYER))

        async def invoke():
            router = handlers_user.create_user_router(db, is_main_bot=True)
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == f"cb_check_{provider}"]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call, bot)

        asyncio.run(invoke())

        if c.blocked:
            assert dump(db) == before and events == [("answer", BUYER, "composite_unsupported", True)], (
                f"p12 cb_check_{provider} must refuse multi-item/request composite before progress and verifier"
            )
            assert SECRET_API_KEY not in str(log.events) + caplog.text
            return

        assert events[0] == ("answer", BUYER, USER_CHECK_PROGRESS, None), f"p12 cb_check_{provider} allowed progress"
        assert events[1][0] == "verify" and events[2] == ("remote", SECRET_API_KEY, "p12-user-token")
        if mode == "wallet_collision":
            assert db.get_topup(c.rid)["status"] == "approved" and db.get_wallet_credit(BUYER) == 321
        else:
            assert events[-1] == ("message", BUYER, USER_PENDING_TEXT)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. Admin provider check callbacks (handlers_admin.py:2194,2370,2563) — 15 cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("provider,mode", USER_PROVIDER_CASES, ids=[f"{p}-{m}" for p, m in USER_PROVIDER_CASES])
def test_p12_admin_provider_check_multiitem(p12_templates, tmp_path, monkeypatch, caplog, provider, mode):
    c = _open_case(p12_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        payment = importlib.import_module(f"{provider}_payment")
        client = importlib.import_module(f"{provider}_client")
        db.set_setting(f"{provider}_api_key", SECRET_API_KEY)
        _seed_decoy_id_100(db, provider)

        iid = _seed_provider_invoice(db, provider, "p12-admin-token", c.kind, c.rid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
        assert iid != c.rid
        before = dump(db)
        events = []

        paid = c.blocked or mode == "wallet_collision"
        remote_status = (
            ("completed" if provider == "noapay" else "PAID" if provider == "blupal" else "paid")
            if paid
            else ("NEW" if provider == "blupal" else "new")
        )

        async def fake_remote(key, ext):
            events.append(("remote", key, ext))
            return {"status": remote_status}

        async def fake_verify_inv(key, ext):
            events.append(("provider_verify", key, ext))

        monkeypatch.setattr(client, "get_invoice", fake_remote)
        if provider == "abangateway":
            monkeypatch.setattr(client, "verify_invoice", fake_verify_inv)

        orig_tvf = payment.try_verify_and_finalize

        async def observed_tvf(d, row):
            events.append(("verify", d is db, dict(row)))
            return await orig_tvf(d, row)

        monkeypatch.setattr(payment, "try_verify_and_finalize", observed_tvf)

        log = TelegramLog()
        bot = SimpleNamespace()

        class Message(FakeMessage):
            async def answer(self, text=None, **kw):
                events.append(("message", self.chat.id, text))
                return await super().answer(text, **kw)

        class Call(FakeCallbackQuery):
            async def answer(self, text=None, show_alert=None, **kw):
                events.append(("answer", self.from_user.id, text, show_alert))
                return await super().answer(text, show_alert, **kw)

        call = Call(log, FakeUser(OWNER), f"check_{provider}_invoice:{iid}", Message(log, OWNER))

        async def invoke():
            router = handlers_admin.create_admin_router(db, is_main_bot=True)
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == f"cb_check_{provider}_invoice"]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call, bot)

        asyncio.run(invoke())

        if c.blocked:
            assert dump(db) == before and events == [("answer", OWNER, "composite_unsupported", True)], (
                f"p12 cb_check_{provider}_invoice must refuse multi-item/request composite before progress and verifier"
            )
            assert SECRET_API_KEY not in str(log.events) + caplog.text
            return

        assert events[0] == ("answer", OWNER, ADMIN_CHECK_PROGRESS, None), f"p12 cb_check_{provider}_invoice allowed"
        assert events[1][0] == "verify" and events[2] == ("remote", SECRET_API_KEY, "p12-admin-token")
        if mode == "wallet_collision":
            assert db.get_topup(c.rid)["status"] == "approved" and db.get_wallet_credit(BUYER) == 321
        else:
            assert events[-1] == ("message", OWNER, ADMIN_PENDING_TEXT)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. Mini App signed webhooks, IPN, status & custom return (6 callers) — 30 cases
# ---------------------------------------------------------------------------

MINIAPP_ROUTES = (
    "nowpayments_ipn",
    "noapay_webhook",
    "sms_forwarder",
    "card_auto_status",
    "custom_webhook",
    "custom_return",
)
MINIAPP_CASES = [(r, m) for r in MINIAPP_ROUTES for m in MODES]


@pytest.mark.parametrize("route,mode", MINIAPP_CASES, ids=[f"{r}-{m}" for r, m in MINIAPP_CASES])
def test_p12_miniapp_webhooks_and_status_multiitem(
    p12_templates, tmp_path_factory, tmp_path, monkeypatch, caplog, route, mode
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    c = _open_case(p12_templates, tmp_path, monkeypatch, mode)
    db = c.db
    monkeypatch.setattr(server, "main_db", db)
    try:
        events = []

        if route == "nowpayments_ipn":
            db.set_setting("nowpayments_ipn_secret", SECRET_WEBHOOK)
            db.create_extra_invoice("nowpayments", "wallet_topup", 999, OTHER, 100, remote_id="r1", order_number="decoy-1", meta={})
            db.create_extra_invoice("nowpayments", "wallet_topup", 999, OTHER, 100, remote_id="r2", order_number="decoy-2", meta={})
            iid = db.create_extra_invoice(
                "nowpayments",
                c.kind,
                c.rid,
                BUYER,
                900,
                remote_id="remote-p12-ipn",
                order_number="p12-ipn-ord",
                meta={"payment_id": "old-id", "keep": "yes"},
            )
            assert iid != c.rid
            before = dump(db)
            orig_merge = database.Database.merge_extra_invoice_meta

            def obs_merge(self, *a, **kw):
                if self.db_path == db.db_path:
                    events.append(("merge", a, kw))
                return orig_merge(self, *a, **kw)

            monkeypatch.setattr(database.Database, "merge_extra_invoice_meta", obs_merge)
            body = {"order_id": "p12-ipn-ord", "payment_id": 8842, "payment_status": "confirmed"}
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
            sig = hmac.new(SECRET_WEBHOOK.encode(), canonical, hashlib.sha512).hexdigest()

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post("/api/webhooks/nowpayments", json=body, headers={"x-nowpayments-sig": sig})

            resp = asyncio.run(call_http())
            if c.blocked:
                assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                    "p12 api_nowpayments_ipn must refuse multi-item/request composite with 403"
                )
                assert events == [] and dump(db) == before, (
                    "p12 api_nowpayments_ipn must refuse multi-item/request composite before metadata merge"
                )
                assert SECRET_WEBHOOK not in resp.text + caplog.text
                return
            assert resp.status_code == 200 and resp.json() == {"ok": True}
            assert len(events) == 1 and events[0][0] == "merge" and events[0][1][0] == iid
            assert json.loads(db.get_extra_invoice(iid)["meta"])["payment_id"] == "8842"

        elif route == "noapay_webhook":
            db.set_setting("noapay_webhook_secret", SECRET_WEBHOOK)
            db.set_setting("noapay_api_key", SECRET_API_KEY)
            _seed_decoy_id_100(db, "noapay")
            iid = _seed_provider_invoice(db, "noapay", "p12-noa-tok", c.kind, c.rid, BUYER, status="pending", created=NOW, updated=NOW)
            before = dump(db)

            async def fake_remote(key, ext):
                events.append(("remote", key, ext))
                return {"status": "completed"}

            monkeypatch.setattr(server.noapay_payment.noapay_client, "get_invoice", fake_remote)
            orig_tvf = server.noapay_payment.try_verify_and_finalize

            async def obs_tvf(d, row):
                events.append(("verify", d.db_path, row["id"]))
                return await orig_tvf(d, row)

            monkeypatch.setattr(server.noapay_payment, "try_verify_and_finalize", obs_tvf)

            async def obs_complete(d, tenant, row):
                events.append(("complete", d.db_path, row["id"]))

            monkeypatch.setattr(server, "_complete_generic_gateway_payment", obs_complete)
            orig_log = database.Database.log_webhook_event

            def obs_log(self, *a, **kw):
                if self.db_path == db.db_path:
                    events.append(("log", kw))
                return orig_log(self, *a, **kw)

            monkeypatch.setattr(database.Database, "log_webhook_event", obs_log)

            body = {"invoice_token": "p12-noa-tok", "status": "completed"}
            raw = json.dumps(body, separators=(",", ":")).encode()
            sig = hmac.new(SECRET_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest()

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post("/api/webhooks/noapay", content=raw, headers={"X-Starbot-Signature": sig})

            resp = asyncio.run(call_http())
            if c.blocked:
                assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                    "p12 api_noapay_webhook must refuse multi-item/request composite with 403"
                )
                assert events == [] and dump(db) == before, (
                    "p12 api_noapay_webhook must refuse multi-item/request composite before verify/log/handoff"
                )
                assert SECRET_WEBHOOK not in resp.text + caplog.text and SECRET_API_KEY not in resp.text + caplog.text
                return
            assert resp.status_code == 200 and resp.json() == {"status": "ok"}
            assert [e[0] for e in events] == ["verify", "remote", "log", "complete"]
            assert db.get_noapay_invoice(iid)["status"] == "completed"

        elif route == "sms_forwarder":
            card = db.create_card_to_card_card("SYNTHETIC-SMS-CARD", "Holder", "Bank")
            db.create_card_to_card_invoice(card, "wallet_topup", 999, OTHER, 150, 151, FUTURE)
            db.create_card_to_card_invoice(card, "wallet_topup", 999, OTHER, 160, 161, FUTURE)
            iid = db.create_card_to_card_invoice(card, c.kind, c.rid, BUYER, 900, 1023, FUTURE)
            assert iid != c.rid
            db.set_setting("card_to_card_sms_webhook_token", SECRET_SMS_TOKEN)
            db.set_setting("card_to_card_sms_amount_unit", "rial")
            before = dump(db)

            orig_match = server.card_to_card_payment.match_and_complete

            def obs_match(d, *a, **kw):
                events.append(("match", d.db_path, a))
                return orig_match(d, *a, **kw)

            monkeypatch.setattr(server.card_to_card_payment, "match_and_complete", obs_match)

            async def obs_complete(d, tenant, row):
                events.append(("complete", d.db_path, row["id"]))

            monkeypatch.setattr(server, "_complete_generic_gateway_payment", obs_complete)

            body = {"matched_amount": "۱۰٬۲۳۰", "sender": "bank", "body": "sms", "device_id": "dev1"}

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post(
                        "/api/webhooks/sms-forwarder", json=body, headers={"X-Webhook-Token": SECRET_SMS_TOKEN}
                    )

            resp = asyncio.run(call_http())
            if c.blocked:
                assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                    "p12 api_sms_forwarder_webhook must refuse multi-item/request composite with 403"
                )
                assert events == [] and dump(db) == before, (
                    "p12 api_sms_forwarder_webhook must refuse multi-item/request composite before match/handoff"
                )
                assert SECRET_SMS_TOKEN not in resp.text + caplog.text
                return
            assert resp.status_code == 200 and resp.json() == {"status": "ok"}
            assert [e[0] for e in events] == ["match", "complete"]
            assert db.get_card_to_card_invoice(iid)["status"] == "completed"

        elif route == "card_auto_status":
            card = db.create_card_to_card_card("SYNTHETIC-STAT-CARD", "Holder", "Bank")
            db.create_card_to_card_invoice(card, "wallet_topup", 999, OTHER, 150, 151, FUTURE)
            db.create_card_to_card_invoice(card, "wallet_topup", 999, OTHER, 160, 161, FUTURE)
            iid = db.create_card_to_card_invoice(card, c.kind, c.rid, BUYER, 900, 1024, FUTURE)
            assert iid != c.rid
            before = dump(db)

            for mname in ("add_or_update_user", "expire_stale_card_to_card_invoices"):
                orig = getattr(database.Database, mname)

                def obs(self, *a, _m=mname, _o=orig, **kw):
                    if self.db_path == db.db_path:
                        events.append((_m, a))
                    return _o(self, *a, **kw)

                monkeypatch.setattr(database.Database, mname, obs)

            headers = {"X-Init-Data": _init_data(MAIN_TOKEN, BUYER)}

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.get(f"/api/card-auto-invoice/{iid}/status", headers=headers)

            resp = asyncio.run(call_http())
            if c.blocked:
                assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
                    "p12 api_card_auto_invoice_status must refuse multi-item/request composite before upsert/expiry"
                )
                assert events == [] and dump(db) == before, (
                    "p12 api_card_auto_invoice_status must refuse multi-item/request composite before upsert/expiry"
                )
                return
            assert resp.status_code == 200 and resp.json() == {"status": "pending", "amount_toman": 1024}
            assert [e[0] for e in events] == ["add_or_update_user", "expire_stale_card_to_card_invoices"]

        else:
            # custom_webhook & custom_return
            gw_cfg = {
                "credentials": {"secret": SECRET_WEBHOOK},
                "webhook_auth": {"mode": "hmac_sha256", "header_name": "X-Signature", "secret_field": "secret"},
                "webhook_mapping": {
                    "txn_id_path": "body.txn",
                    "status_path": "body.status",
                    "success_values": ["paid"],
                    "amount_path": "body.amount",
                },
                "verify_enabled": True,
                "amount_currency": "rial",
                "amount_multiplier": 2,
                "amount_tolerance_percent": 1,
                "verify_request": {
                    "url": "https://synthetic.invalid/{tenant_id}/verify",
                    "body": {"amount": "{amount}", "toman": "{amount_toman}", "txn": "{order_id}"},
                },
                "verify_response": {"status_path": "result.state", "success_values": ["paid"], "amount_path": "result.amount"},
            }
            gid = db.create_custom_gateway("p12gw", "P12 GW", gw_cfg, enabled=True)
            db.create_custom_gateway_invoice(gid, "p12-decoy-1", "wallet_topup", 999, OTHER, 100)
            db.create_custom_gateway_invoice(gid, "p12-decoy-2", "wallet_topup", 999, OTHER, 100)
            iid = db.create_custom_gateway_invoice(gid, "p12-custom-txn", c.kind, c.rid, BUYER, 900)
            assert iid != c.rid
            before = dump(db)

            orig_log = database.Database.log_webhook_event

            def obs_log(self, *a, **kw):
                if self.db_path == db.db_path:
                    events.append(("log", kw))
                return orig_log(self, *a, **kw)

            monkeypatch.setattr(database.Database, "log_webhook_event", obs_log)

            async def fake_http(method, url, headers, body_type, body):
                events.append(("remote", method, url))
                return {"result": {"state": "paid", "amount": 891}}

            monkeypatch.setattr(server.payment_engine, "_http_request", fake_http)

            async def obs_complete(d, tenant, row):
                events.append(("complete", d.db_path, row["id"]))

            monkeypatch.setattr(server, "_complete_generic_gateway_payment", obs_complete)

            if route == "custom_webhook":
                body = {"txn": "p12-custom-txn", "status": "paid", "amount": 891}
                raw = json.dumps(body, separators=(",", ":")).encode()
                sig = hmac.new(SECRET_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest()

                async def call_http():
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                        base_url="http://miniapp.test",
                    ) as client:
                        return await client.post("/api/webhooks/custom/p12gw", content=raw, headers={"X-Signature": sig})

                resp = asyncio.run(call_http())
                if c.blocked:
                    assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                        "p12 api_custom_gateway_webhook must refuse multi-item/request composite before log/complete"
                    )
                    assert events == [] and dump(db) == before, (
                        "p12 api_custom_gateway_webhook must refuse multi-item/request composite before log/complete"
                    )
                    assert SECRET_WEBHOOK not in resp.text + caplog.text
                    return
                assert resp.status_code == 200 and resp.json() == {"status": "ok"}
                assert [e[0] for e in events] == ["log", "complete"]
                assert db.get_custom_gateway_invoice(iid)["status"] == "completed"
            else:
                async def call_http():
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                        base_url="http://miniapp.test",
                    ) as client:
                        return await client.get("/api/pay/custom/p12gw/return?txn=p12-custom-txn&code=ok")

                resp = asyncio.run(call_http())
                if c.blocked:
                    assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                        "p12 api_custom_gateway_return must refuse multi-item/request composite before remote verify"
                    )
                    assert events == [] and dump(db) == before, (
                        "p12 api_custom_gateway_return must refuse multi-item/request composite before remote verify"
                    )
                    assert SECRET_WEBHOOK not in resp.text + caplog.text
                    return
                assert resp.status_code == 200 and "پرداخت شما تایید شد" in resp.text
                assert [e[0] for e in events] == ["remote", "complete"]
                assert db.get_custom_gateway_invoice(iid)["status"] == "completed"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 5. Provider DB maintenance (12 callers across 4 providers) — 60 cases
# ---------------------------------------------------------------------------

MAINT_PROVIDERS = ("crypto", "abangateway", "blupal", "noapay")
MAINT_OPS = ("expire", "purge", "cancel")
MAINT_CASES = [(p, op, m) for p in MAINT_PROVIDERS for op in MAINT_OPS for m in MODES]


@pytest.mark.parametrize("provider,op,mode", MAINT_CASES, ids=[f"{p}-{op}-{m}" for p, op, m in MAINT_CASES])
def test_p12_provider_db_maintenance_multiitem(p12_templates, tmp_path, monkeypatch, caplog, provider, op, mode):
    c = _open_case(p12_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        table = f"{provider}_invoices"
        _seed_decoy_id_100(db, provider)
        status = "completed" if op == "purge" else "pending"
        chosen = _seed_provider_invoice(db, provider, "p12-chosen", c.kind, c.rid, BUYER, status=status, created=OLD, updated=OLD, expires=OLD)
        sibling = _seed_provider_invoice(db, provider, "p12-sib", "reseller_request", c.rid_allowed, OTHER, status=status, created=OLD, updated=OLD, expires=OLD)
        assert chosen != c.rid and sibling != c.rid_allowed

        before = _table_rows(db, table)
        snapshot = dump(db)
        expected = {i: dict(r) for i, r in before.items()}
        affected = [sibling] + ([] if c.blocked else [chosen])
        if op == "expire":
            for i in affected:
                expected[i].update(status="expired", updated_at=NOW)
        elif op == "purge":
            for i in affected:
                del expected[i]
        elif not c.blocked:
            del expected[chosen]

        caplog.set_level(logging.WARNING)
        error = None
        result = None
        try:
            if op == "expire":
                result = getattr(db, f"expire_stale_{provider}_invoices")()
            elif op == "purge":
                result = getattr(db, f"purge_old_{provider}_invoices")(days=7)
            else:
                result = getattr(db, f"cancel_and_delete_{provider}_invoice")(chosen)
        except ValueError as exc:
            error = str(exc)

        assert _table_rows(db, table) == expected, (
            f"p12 {provider} {op} must protect multi-item/request composite bytes and update eligible siblings"
        )
        if c.blocked:
            if op == "cancel":
                assert error is not None and "composite" in error.lower(), (
                    f"p12 {provider} cancel explicit composite refusal before DELETE"
                )
            else:
                assert error is None and "composite_unsupported" in caplog.text, (
                    f"p12 {provider} {op} explicit composite_unsupported diagnostic"
                )
        else:
            assert error is None and result is None, f"p12 {provider} {op} allowed mode succeeds"
        assert _non_table(dump(db), table) == _non_table(snapshot, table)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 6. Admin provider list/view/cancel callbacks (12 callers) — 60 cases
# ---------------------------------------------------------------------------

ADMIN_OPS = ("list", "view", "cancel")
ADMIN_CASES = [(p, op, m) for p in MAINT_PROVIDERS for op in ADMIN_OPS for m in MODES]


def _flat_callbacks(markup) -> list[str]:
    out = []
    for row in getattr(markup, "inline_keyboard", []):
        for btn in row:
            if btn.callback_data:
                out.append(btn.callback_data)
    return out


@pytest.mark.parametrize("provider,op,mode", ADMIN_CASES, ids=[f"{p}-{op}-{m}" for p, op, m in ADMIN_CASES])
def test_p12_admin_provider_list_view_cancel_multiitem(
    p12_templates, tmp_path, monkeypatch, caplog, provider, op, mode
):
    c = _open_case(p12_templates, tmp_path, monkeypatch, mode)
    db = c.db
    try:
        table = f"{provider}_invoices"
        _seed_decoy_id_100(db, provider)
        iid = _seed_provider_invoice(db, provider, "p12-adm-sel", c.kind, c.rid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
        sib = _seed_provider_invoice(db, provider, "p12-adm-sib", "reseller_request", c.rid_allowed, OTHER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
        stale_comp = None
        if op == "list":
            stale_comp = _seed_provider_invoice(db, provider, "p12-adm-stale", c.kind, c.rid, BUYER, status="pending", created=OLD, updated=OLD, expires=OLD)

        before = _table_rows(db, table)
        snapshot = dump(db)
        events = []

        # Permissive DB cancel in blocked mode so callback guard cannot be masked by DB guard.
        cancel_method = f"cancel_and_delete_{provider}_invoice"
        orig_cancel = getattr(db, cancel_method)

        def obs_cancel(inv_id):
            events.append(("delete", inv_id))
            if c.blocked:
                with db._get_conn() as conn:
                    conn.execute(f"DELETE FROM {table} WHERE id=?", (inv_id,))
            else:
                return orig_cancel(inv_id)

        monkeypatch.setattr(db, cancel_method, obs_cancel)

        actor = SimpleNamespace(id=OWNER)

        class Message:
            chat = SimpleNamespace(id=OWNER)

            async def edit_text(self, text, **kw):
                events.append(("edit", text, _flat_callbacks(kw["reply_markup"])))

        async def answer(text=None, **kw):
            events.append(("answer", OWNER, text, kw))

        cb_data = (
            f"adm_{provider}_payments"
            if op == "list"
            else f"{op}_{provider}_invoice:{iid}"
        )
        call = SimpleNamespace(from_user=actor, data=cb_data, message=Message(), answer=answer)
        caplog.set_level(logging.WARNING)

        async def invoke():
            router = handlers_admin.create_admin_router(db, is_main_bot=True)
            cb_name = (
                f"cb_admin_{provider}_payments"
                if op == "list"
                else f"cb_{op}_{provider}_invoice"
            )
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == cb_name]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call)

        asyncio.run(invoke())

        if op == "list":
            edits = [e for e in events if e[0] == "edit"]
            assert len(edits) == 1
            cbs = edits[0][2]
            assert f"view_{provider}_invoice:{sib}" in cbs
            if c.blocked:
                assert f"view_{provider}_invoice:{iid}" not in cbs and f"cancel_{provider}_invoice:{iid}" not in cbs, (
                    f"p12 cb_admin_{provider}_payments must exclude multi-item/request composite from rendered list"
                )
                assert any(
                    r.funcName == f"cb_admin_{provider}_payments" and "composite" in r.getMessage().lower()
                    for r in caplog.records
                ), f"p12 cb_admin_{provider}_payments must log explicit composite exclusion diagnostic"
                assert _table_rows(db, table)[stale_comp] == before[stale_comp], (
                    f"p12 cb_admin_{provider}_payments housekeeping preserves stale composite invoice"
                )
            else:
                assert f"view_{provider}_invoice:{iid}" in cbs, (
                    f"p12 cb_admin_{provider}_payments allowed mode keeps selected invoice visible"
                )
        elif c.blocked:
            assert _table_rows(db, table) == before and events == [
                ("answer", OWNER, "composite_unsupported", {"show_alert": True})
            ], f"p12 cb_{op}_{provider}_invoice must refuse multi-item/request composite before render/DELETE"
            assert "p12-adm-sel" not in str(events) + caplog.text and "https://" not in str(events) + caplog.text
        elif op == "view":
            assert [e[0] for e in events] == ["edit", "answer"]
            assert f"#{iid}" in events[0][1] and f"cancel_{provider}_invoice:{iid}" in events[0][2]
            assert _table_rows(db, table) == before
        else:
            assert events[0] == ("delete", iid) and events[1] == ("answer", OWNER, CANCEL_OK_TEXT, {})
            assert iid not in _table_rows(db, table) and sib in _table_rows(db, table)
            edits = [e for e in events if e[0] == "edit"]
            assert len(edits) == 1 and f"view_{provider}_invoice:{sib}" in edits[0][2]
        assert _non_table(dump(db), table) == _non_table(snapshot, table)
    finally:
        db.close()
