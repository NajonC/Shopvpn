"""T050-CG-P13: Renewal originating purchase target['order_id'] & webhook custom-product guards (T050 / T051–T053).

Closes ALL 52 rows of Astra findings.tsv:9,183-185,190-237 on real composite.migrations.migrate v1
SQLite schemas (plus optional custom_config_products.service_kind where custom-product marking is
exercised; ZERO synthetic configs/custom_configs.service_kind and ZERO DB row-reader monkeypatching):

1. Direct renewal engine (1 caller; findings.tsv:L9):
   - renewal_engine.py:20 execute_renewal
2. Mini App order webhooks (3 callers; findings.tsv:L183-185):
   - miniapp/server.py:1952 api_abangateway_webhook
   - miniapp/server.py:2226 api_blupal_webhook
   - miniapp/server.py:3463 api_plisio_webhook
3. Manual order review (4 callers; findings.tsv:L190-192,L237):
   - admin_panel/server.py:2241 api_approve_order
   - admin_panel/server.py:2358 api_reject_order
   - handlers_admin.py:1777 cb_order_approve
   - handlers_admin.py:1977 cb_order_reject
4. Mini App signed order invoice creation (7 callers; findings.tsv:L193-199):
   - miniapp/server.py:1848 api_order_crypto_invoice
   - miniapp/server.py:1910 api_order_abangateway_invoice
   - miniapp/server.py:2184 api_order_blupal_invoice
   - miniapp/server.py:2454 api_order_noapay_invoice
   - miniapp/server.py:2564 api_order_extra_gateway_invoice
   - miniapp/server.py:3183 api_order_custom_gateway_invoice
   - miniapp/server.py:3310 api_order_card_auto_invoice
5. All 37 _p34_blocked_invoice callers (findings.tsv:L200-236):
   - User Telegram status (4): handlers_user.py:334,923,960,997
   - Admin Telegram check (3): handlers_admin.py:2194,2370,2563
   - Mini App webhooks/IPN/status/return (6): miniapp/server.py:2611,2636,3351,3340,3224,3397
   - Provider DB maintenance (12): database.py:5126,5138,5143,5205,5215,5220,5293,5304,5309,5371,5382,5387
   - Admin Telegram list/view/cancel (12): handlers_admin.py:2039,2056,2101,2135,2152,2223,2312,2329,2399,2503,2520,2592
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
    RecordingBot,
    TelegramLog,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

import card_to_card_payment
from composite import migrations
import database
import extra_gateway_payment
import extra_gateway_registry
import handlers_admin
import handlers_user
import renewal_engine
from tests._harness.legacy_web import drain_tasks, load_admin_panel, session_cookie
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _init_data, _load_miniapp
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_card_status_guards import REVIEW

OWNER = 9001
BUYER = 5101
OTHER = 5102

SECRET_PANEL_PASS = "p13-synthetic-panel-pass"
SECRET_CUSTOM_URL = "https://secret.example.invalid/p13-custom-sub"
SECRET_POOL_LINK = "vless://p13-secret-pool-link"
SECRET_RECEIPT = "SECRET-P13-RECEIPT"
SECRET_WEBHOOK = "p13-synthetic-webhook-secret"
SECRET_API_KEY = "p13-synthetic-api-key"
SECRET_SMS_TOKEN = "p13-synthetic-sms-token"
SECRET_PLISIO_KEY = "p13-synthetic-plisio-key"

USER_CHECK_PROGRESS = "در حال بررسی وضعیت پرداخت..."
ADMIN_CHECK_PROGRESS = "در حال بررسی..."
USER_PENDING_TEXT = "⏳ هنوز واریزی برای این فاکتور تایید نشده. کمی صبر کن و دوباره بررسی کن."
ADMIN_PENDING_TEXT = "⏳ هنوز واریزی برای این فاکتور تایید نشده."
CANCEL_OK_TEXT = "✅ فاکتور لغو و حذف شد."
RENEWED_TEXT = "✅ سرویس شما با موفقیت تمدید شد."


class Clock(datetime):
    @classmethod
    def utcnow(cls):
        return cls(2026, 12, 5, 12, 0, 0)


NOW = Clock.utcnow().isoformat()
OLD = "2026-11-01T00:00:00"
FUTURE = "2027-01-01T00:00:00"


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


def _sign_plisio(api_key: str, payload: dict) -> dict:
    ordered = dict(payload)
    ordered.pop("verify_hash", None)
    raw = json.dumps(ordered, separators=(",", ":"), ensure_ascii=False)
    sig = hmac.new(api_key.encode(), raw.encode("utf-8"), hashlib.sha1).hexdigest()
    return {**ordered, "verify_hash": sig}


def _build_template(tpl_dir: Path, *, add_ccp_kind: bool) -> tuple[Path, dict]:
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
        expected_release="001-composite-subscriptions-p13",
    )
    db = database.Database(str(db_path))
    assert "service_kind" in _table_cols(db, "orders")
    assert "service_kind" in _table_cols(db, "products")
    assert "service_kind" not in _table_cols(db, "configs")
    assert "service_kind" not in _table_cols(db, "custom_configs")
    assert "service_kind" not in _table_cols(db, "custom_config_products")
    if add_ccp_kind:
        with db._get_conn() as conn:
            conn.execute("ALTER TABLE custom_config_products ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
        assert "service_kind" in _table_cols(db, "custom_config_products")

    db.add_or_update_user(BUYER, "buyer5101", "Buyer")
    db.add_or_update_user(OTHER, "other5102", "Other")
    db.add_wallet_credit(BUYER, 2000)
    db.add_wallet_credit(OTHER, 5000)
    web_owner_id = db.create_web_admin("owner", "synthetic-hash", role="owner")

    cat = db.add_category("Catalog P13")
    # Create prod_comp FIRST so prod_comp == 1 collides numerically with cp_leg == 1.
    prod_comp = db.add_product(cat, "Composite Product P13", 900)
    prod_leg = db.add_product(cat, "Legacy Pool Product P13", 900)
    with db._get_conn() as conn:
        conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (prod_comp,))
        conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (prod_leg,))

    sid = db.add_panel_server("Synthetic P13", "3xui", "https://panel.example.invalid", "synth-u", SECRET_PANEL_PASS)
    cp_leg = db.create_custom_config_product("Legacy Custom Product P13", sid, flat_price_per_gb=1000)
    cp_comp = db.create_custom_config_product("Composite Custom Product P13", sid, flat_price_per_gb=1000)
    assert cp_leg == prod_comp, "cp_leg must numerically collide with prod_comp"
    if add_ccp_kind:
        with db._get_conn() as conn:
            conn.execute("UPDATE custom_config_products SET service_kind='legacy' WHERE id=?", (cp_leg,))
            conn.execute("UPDATE custom_config_products SET service_kind='composite' WHERE id=?", (cp_comp,))

    # Originating purchase orders (all reference prod_leg='legacy'; ONLY orders.service_kind differs!)
    orig_comp = db.create_order(BUYER, prod_leg, 900)
    orig_leg = db.create_order(BUYER, prod_leg, 900)
    orig_other_comp = db.create_order(OTHER, prod_leg, 900)
    unrelated_buyer_comp = db.create_order(BUYER, prod_leg, 900)
    with db._get_conn() as conn:
        conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (orig_comp,))
        conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (orig_leg,))
        conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (orig_other_comp,))
        conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (unrelated_buyer_comp,))

    # Owned custom_configs targets for BUYER
    cc_orig_comp = db.add_custom_config(
        BUYER, sid, "p13_cc_comp", 10, 30, SECRET_CUSTOM_URL,
        order_id=orig_comp, expires_at="2030-01-01T00:00:00", product_id=cp_leg,
    )
    cc_orig_leg = db.add_custom_config(
        BUYER, sid, "p13_cc_leg", 10, 30, SECRET_CUSTOM_URL,
        order_id=orig_leg, expires_at="2030-01-01T00:00:00", product_id=cp_leg,
    )
    cc_orig_other = db.add_custom_config(
        BUYER, sid, "p13_cc_other", 10, 30, SECRET_CUSTOM_URL,
        order_id=orig_other_comp, expires_at="2030-01-01T00:00:00", product_id=cp_leg,
    )
    cc_orig_null = db.add_custom_config(
        BUYER, sid, "p13_cc_null", 10, 30, SECRET_CUSTOM_URL,
        order_id=None, expires_at="2030-01-01T00:00:00", product_id=cp_leg,
    )
    cc_prod_comp = db.add_custom_config(
        BUYER, sid, "p13_cc_prod_comp", 10, 30, SECRET_CUSTOM_URL,
        order_id=orig_leg, expires_at="2030-01-01T00:00:00", product_id=cp_comp,
    )
    # Unrelated sibling custom config
    cc_sibling = db.add_custom_config(
        OTHER, sid, "p13_cc_sibling", 77, 60, "https://sibling.example.invalid/cc",
        order_id=orig_other_comp, expires_at="2030-01-01T00:00:00", product_id=cp_leg,
    )

    # Owned bank configs targets for BUYER (all product_id = prod_leg='legacy')
    db.add_configs(
        prod_leg,
        [
            f"{SECRET_POOL_LINK}-comp",
            f"{SECRET_POOL_LINK}-leg",
            f"{SECRET_POOL_LINK}-other",
            f"{SECRET_POOL_LINK}-null",
            "vless://p13-sibling-pool",
        ],
    )
    with db._get_conn() as conn:
        cfg_ids = [r["id"] for r in conn.execute("SELECT id FROM configs ORDER BY id").fetchall()]
        cfg_orig_comp, cfg_orig_leg, cfg_orig_other, cfg_orig_null, cfg_sibling = cfg_ids
        for cid, owner_uid, orig_id in (
            (cfg_orig_comp, BUYER, orig_comp),
            (cfg_orig_leg, BUYER, orig_leg),
            (cfg_orig_other, BUYER, orig_other_comp),
            (cfg_orig_null, BUYER, None),
            (cfg_sibling, OTHER, orig_other_comp),
        ):
            conn.execute(
                "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=?, expires_at='2030-01-01T00:00:00' WHERE id=?",
                (owner_uid, orig_id, cid),
            )

    # Ordinary legacy approved order for OTHER (used as eligible sibling invoice ref_id in DB maintenance/lists)
    sibling_allowed_oid = db.create_order(OTHER, prod_leg, 900)
    with db._get_conn() as conn:
        conn.execute("UPDATE orders SET status='approved', service_kind='legacy' WHERE id=?", (sibling_allowed_oid,))

    db.close()
    ids = {
        "web_owner_id": web_owner_id,
        "sid": sid,
        "prod_comp": prod_comp,
        "prod_leg": prod_leg,
        "cp_leg": cp_leg,
        "cp_comp": cp_comp,
        "orig_comp": orig_comp,
        "orig_leg": orig_leg,
        "orig_other_comp": orig_other_comp,
        "unrelated_buyer_comp": unrelated_buyer_comp,
        "cc_orig_comp": cc_orig_comp,
        "cc_orig_leg": cc_orig_leg,
        "cc_orig_other": cc_orig_other,
        "cc_orig_null": cc_orig_null,
        "cc_prod_comp": cc_prod_comp,
        "cc_sibling": cc_sibling,
        "cfg_orig_comp": cfg_orig_comp,
        "cfg_orig_leg": cfg_orig_leg,
        "cfg_orig_other": cfg_orig_other,
        "cfg_orig_null": cfg_orig_null,
        "cfg_sibling": cfg_sibling,
        "sibling_allowed_oid": sibling_allowed_oid,
    }
    return db_path, ids


@pytest.fixture(scope="module")
def p13_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p13_templates")
    p_v1, ids_v1 = _build_template(root / "v1", add_ccp_kind=False)
    p_ccp, ids_ccp = _build_template(root / "v1_ccp", add_ccp_kind=True)
    return {"v1": (p_v1, ids_v1), "v1_ccp": (p_ccp, ids_ccp)}


def _open_db(p13_templates, tmp_path: Path, monkeypatch, *, variant: str = "v1") -> SimpleNamespace:
    monkeypatch.setattr(database, "datetime", Clock)
    src, ids = p13_templates[variant]
    dst = tmp_path / f"case_{variant}.db"
    shutil.copyfile(src, dst)
    db = database.Database(str(dst))
    return SimpleNamespace(db=db, **ids)


def _create_renewal_for_mode(c: SimpleNamespace, mode: str, *, wallet_used: int = 0) -> tuple[int, bool]:
    """Create a pending legacy renewal order for the requested originating-order mode."""
    db = c.db
    if mode == "custom_orig_composite":
        oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_comp, "full", 20, 30, 1000, wallet_used=wallet_used)
        blocked = True
    elif mode == "pool_orig_composite":
        oid = db.create_renewal_order(BUYER, "config", c.cfg_orig_comp, "full", 0, 30, 1000, wallet_used=wallet_used)
        blocked = True
    elif mode == "custom_orig_legacy":
        oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_leg, "full", 20, 30, 1000, wallet_used=wallet_used)
        blocked = False
    elif mode == "pool_orig_legacy":
        oid = db.create_renewal_order(BUYER, "config", c.cfg_orig_leg, "full", 0, 30, 1000, wallet_used=wallet_used)
        blocked = False
    elif mode == "custom_orig_other_owner":
        oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_other, "full", 20, 30, 1000, wallet_used=wallet_used)
        blocked = False
    elif mode == "pool_orig_other_owner":
        oid = db.create_renewal_order(BUYER, "config", c.cfg_orig_other, "full", 0, 30, 1000, wallet_used=wallet_used)
        blocked = False
    elif mode == "custom_orig_null":
        oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_null, "full", 20, 30, 1000, wallet_used=wallet_used)
        blocked = False
    elif mode == "pool_orig_null":
        oid = db.create_renewal_order(BUYER, "config", c.cfg_orig_null, "full", 0, 30, 1000, wallet_used=wallet_used)
        blocked = False
    else:
        raise ValueError(mode)
    with db._get_conn() as conn:
        conn.execute(
            "UPDATE orders SET service_kind='legacy', receipt_file_id=? WHERE id=?",
            (SECRET_RECEIPT, oid),
        )
    return oid, blocked


def _seed_decoy_id_100(db: database.Database, provider: str):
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


def _make_fake_provider(events: list, expected_sid: int):
    class Provider:
        async def update_user(self, username, **kw):
            events.append(("update_user", username, kw))

        async def get_user_usage(self, username):
            events.append(("get_user_usage", username))
            return {"data_limit_bytes": 26 * 1024**3}

    def factory(server):
        events.append(("get_provider", server["id"]))
        assert server["id"] == expected_sid
        return Provider()

    return factory


# ---------------------------------------------------------------------------
# Group A: Direct renewal_engine.execute_renewal (findings.tsv:L9) — 8 cases
# ---------------------------------------------------------------------------

ENGINE_CASES = [
    ("custom", "custom_orig_composite"),
    ("custom", "custom_orig_legacy"),
    ("custom", "custom_orig_other_owner"),
    ("custom", "custom_orig_null"),
    ("config", "pool_orig_composite"),
    ("config", "pool_orig_legacy"),
    ("config", "pool_orig_other_owner"),
    ("config", "pool_orig_null"),
]


@pytest.mark.parametrize("target_kind,mode", ENGINE_CASES, ids=[f"{k}-{m}" for k, m in ENGINE_CASES])
def test_p13_execute_renewal_originating_order(p13_templates, tmp_path, monkeypatch, caplog, target_kind, mode):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        order = db.get_order(oid)
        events = []
        monkeypatch.setattr(renewal_engine, "get_provider", _make_fake_provider(events, c.sid))

        orig_apply = db.apply_custom_config_renewal

        def obs_apply(*a, **kw):
            events.append(("apply_custom_config_renewal", a, kw))
            return orig_apply(*a, **kw)

        monkeypatch.setattr(db, "apply_custom_config_renewal", obs_apply)

        orig_extend = db.extend_pool_config_expiry

        def obs_extend(*a, **kw):
            events.append(("extend_pool_config_expiry", a, kw))
            return orig_extend(*a, **kw)

        monkeypatch.setattr(db, "extend_pool_config_expiry", obs_extend)

        before = dump(db)
        if blocked:
            err = None
            try:
                asyncio.run(renewal_engine.execute_renewal(db, order))
            except renewal_engine.RenewalError as exc:
                err = str(exc)
            assert events == [] and dump(db) == before, (
                f"p13 execute_renewal ({target_kind}) must refuse composite originating order before remote/local effects"
            )
            assert err is not None and "composite" in err.lower(), (
                f"p13 execute_renewal ({target_kind}) must raise explicit composite RenewalError"
            )
            assert all(s not in err + caplog.text for s in (SECRET_CUSTOM_URL, SECRET_POOL_LINK, SECRET_PANEL_PASS))
            return

        try:
            res = asyncio.run(renewal_engine.execute_renewal(db, order))
        except renewal_engine.RenewalError as exc:
            assert False, f"p13 execute_renewal permitted {mode} wrongly refused: {exc}"
        assert res == RENEWED_TEXT, f"p13 execute_renewal permitted {mode} must succeed"
        if target_kind == "custom":
            assert [e[0] for e in events] == ["get_provider", "update_user", "get_user_usage", "apply_custom_config_renewal"]
            target_id = order["renewal_target_id"]
            row = db.get_custom_config_by_id(target_id)
            assert row["volume_gb"] == 26 and row["duration_days"] == 60
        else:
            assert [e[0] for e in events] == ["extend_pool_config_expiry"]
            target_id = order["renewal_target_id"]
            assert db.get_config_by_id(target_id)["expires_at"] == "2030-01-31T00:00:00"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group B: Mini App order webhooks (api_abangateway_webhook, api_blupal_webhook,
#          api_plisio_webhook; findings.tsv:L183-185) — 22 cases
# ---------------------------------------------------------------------------

WEBHOOK_GATEWAYS = ("abangateway", "blupal", "plisio")
WEBHOOK_MODES = (
    "custom_purchase_product",
    "custom_renewal_product",
    "custom_renewal_orig",
    "pool_renewal_orig",
    "custom_purchase_legacy",
    "custom_renewal_legacy_orig",
    "pool_renewal_other_owner_orig",
)
WEBHOOK_BLOCKED = {
    "custom_purchase_product",
    "custom_renewal_product",
    "custom_renewal_orig",
    "pool_renewal_orig",
}
WEBHOOK_CASES = [(g, m) for g in WEBHOOK_GATEWAYS for m in WEBHOOK_MODES]


@pytest.mark.parametrize("gateway,mode", WEBHOOK_CASES, ids=[f"{g}-{m}" for g, m in WEBHOOK_CASES])
def test_p13_miniapp_webhooks_custom_product_and_origin(
    p13_templates, tmp_path_factory, tmp_path, monkeypatch, caplog, gateway, mode
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1_ccp")
    db = c.db
    monkeypatch.setattr(server, "main_db", db)
    try:
        if mode == "custom_purchase_product":
            oid = db.create_custom_config_order(BUYER, 20, "p13_new_comp", c.sid, 1000, custom_product_id=c.cp_comp, custom_duration_days=30)
        elif mode == "custom_purchase_legacy":
            oid = db.create_custom_config_order(BUYER, 20, "p13_new_leg", c.sid, 1000, custom_product_id=c.cp_leg, custom_duration_days=30)
        elif mode == "custom_renewal_product":
            oid = db.create_renewal_order(BUYER, "custom", c.cc_prod_comp, "full", 20, 30, 1000)
        elif mode == "custom_renewal_orig":
            oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_comp, "full", 20, 30, 1000)
        elif mode == "pool_renewal_orig":
            oid = db.create_renewal_order(BUYER, "config", c.cfg_orig_comp, "full", 0, 30, 1000)
        elif mode == "custom_renewal_legacy_orig":
            oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_leg, "full", 20, 30, 1000)
        elif mode == "pool_renewal_other_owner_orig":
            oid = db.create_renewal_order(BUYER, "config", c.cfg_orig_other, "full", 0, 30, 1000)
        else:
            raise ValueError(mode)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='legacy' WHERE id=?", (oid,))

        blocked = mode in WEBHOOK_BLOCKED
        events = []
        tg_posts = []
        monkeypatch.setattr(renewal_engine, "get_provider", _make_fake_provider(events, c.sid))

        class FakeSession:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, json=None, **kw):
                tg_posts.append((url, json))
                events.append(("tg_post", json.get("chat_id") if isinstance(json, dict) else None))
                return SimpleNamespace(status=200)

        monkeypatch.setattr(server.aiohttp, "ClientSession", FakeSession)

        orig_log = database.Database.log_webhook_event

        def obs_log(self, *a, **kw):
            if self.db_path == db.db_path:
                events.append(("log_webhook_event", kw.get("gateway"), kw.get("verified")))
            return orig_log(self, *a, **kw)

        monkeypatch.setattr(database.Database, "log_webhook_event", obs_log)

        orig_claim = database.Database.claim_order

        def obs_claim(self, *a, **kw):
            if self.db_path == db.db_path:
                events.append(("claim_order", a))
            return orig_claim(self, *a, **kw)

        monkeypatch.setattr(database.Database, "claim_order", obs_claim)

        if gateway in ("abangateway", "blupal"):
            db.set_setting(f"{gateway}_api_key", SECRET_API_KEY)
            _seed_decoy_id_100(db, gateway)
            token = f"p13-{gateway}-inv"
            iid = _seed_provider_invoice(db, gateway, token, "order", oid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
            payment_mod = getattr(server, f"{gateway}_payment")
            client_mod = importlib.import_module(f"{gateway}_client")

            async def fake_get_inv(key, ext):
                events.append(("remote_get_invoice", key, ext))
                return {"status": "PAID" if gateway == "blupal" else "paid"}

            async def fake_verify_inv(key, ext):
                events.append(("remote_verify_invoice", key, ext))

            monkeypatch.setattr(client_mod, "get_invoice", fake_get_inv)
            if gateway == "abangateway":
                monkeypatch.setattr(client_mod, "verify_invoice", fake_verify_inv)

            orig_tvf = payment_mod.try_verify_and_finalize

            async def obs_tvf(d, inv):
                events.append(("try_verify_and_finalize", inv["id"]))
                return await orig_tvf(d, inv)

            monkeypatch.setattr(payment_mod, "try_verify_and_finalize", obs_tvf)
            before = dump(db)

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post(f"/api/webhooks/{gateway}", json={"invoice_id": token})

            resp = asyncio.run(call_http())
            if blocked:
                assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
                    f"p13 api_{gateway}_webhook ({mode}) must refuse composite with HTTP 403"
                )
                assert events == [] and tg_posts == [] and dump(db) == before, (
                    f"p13 api_{gateway}_webhook ({mode}) must refuse before verifier/log/claim/renewal/delivery"
                )
                assert all(
                    s not in resp.text + caplog.text
                    for s in (SECRET_API_KEY, SECRET_CUSTOM_URL, SECRET_POOL_LINK, SECRET_PANEL_PASS)
                )
                return

            assert resp.status_code == 200 and resp.json() == {"status": "ok"}, (
                f"p13 api_{gateway}_webhook permitted {mode} must succeed"
            )
            assert events[0] == ("try_verify_and_finalize", iid)
            assert any(e[0] == "log_webhook_event" and e[2] is True for e in events)
            if mode == "custom_purchase_legacy":
                assert len(tg_posts) == 1 and tg_posts[0][1]["chat_id"] == BUYER
                assert "بررسی وضعیت پرداخت" in tg_posts[0][1]["text"]
            elif mode == "custom_renewal_legacy_orig":
                assert db.get_order(oid)["status"] == "approved"
                assert db.get_custom_config_by_id(c.cc_orig_leg)["volume_gb"] == 26
                assert any(p[1]["chat_id"] == BUYER and p[1]["text"] == RENEWED_TEXT for p in tg_posts)
            else:
                assert db.get_order(oid)["status"] == "approved"
                assert db.get_config_by_id(c.cfg_orig_other)["expires_at"] == "2030-01-31T00:00:00"
                assert any(p[1]["chat_id"] == BUYER and p[1]["text"] == RENEWED_TEXT for p in tg_posts)
        else:
            # Plisio webhook
            db.set_setting("plisio_api_key", SECRET_PLISIO_KEY)
            _seed_decoy_id_100(db, "crypto")
            txn = "p13-plisio-txn"
            iid = _seed_provider_invoice(db, "crypto", txn, "order", oid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
            body = _sign_plisio(SECRET_PLISIO_KEY, {"txn_id": txn, "status": "completed", "currency": "USDT_TRX"})
            before = dump(db)

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post("/api/webhooks/plisio", json=body)

            resp = asyncio.run(call_http())
            if blocked:
                assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
                    f"p13 api_plisio_webhook ({mode}) must refuse composite with HTTP 403"
                )
                assert events == [] and tg_posts == [] and dump(db) == before, (
                    f"p13 api_plisio_webhook ({mode}) must refuse before log_webhook_event/status/claim/renewal/delivery"
                )
                assert all(
                    s not in resp.text + caplog.text
                    for s in (SECRET_PLISIO_KEY, SECRET_CUSTOM_URL, SECRET_POOL_LINK, SECRET_PANEL_PASS)
                )
                return

            assert resp.status_code == 200 and resp.json() == {"status": "ok"}, (
                f"p13 api_plisio_webhook permitted {mode} must succeed"
            )
            assert events[0] == ("log_webhook_event", "plisio", True)
            assert db.get_crypto_invoice(iid)["status"] == "completed"
            if mode == "custom_purchase_legacy":
                assert db.get_order(oid)["status"] == "pending"
                assert any(p[1]["chat_id"] == OWNER for p in tg_posts)
            elif mode == "custom_renewal_legacy_orig":
                assert db.get_order(oid)["status"] == "approved"
                assert db.get_custom_config_by_id(c.cc_orig_leg)["volume_gb"] == 26
            else:
                assert db.get_order(oid)["status"] == "approved"
                assert db.get_config_by_id(c.cfg_orig_other)["expires_at"] == "2030-01-31T00:00:00"
    finally:
        db.close()


def test_p13_plisio_bad_signature_before_composite(p13_templates, tmp_path_factory, tmp_path, monkeypatch, caplog):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1_ccp")
    db = c.db
    monkeypatch.setattr(server, "main_db", db)
    try:
        oid = db.create_renewal_order(BUYER, "custom", c.cc_orig_comp, "full", 20, 30, 1000)
        db.set_setting("plisio_api_key", SECRET_PLISIO_KEY)
        _seed_decoy_id_100(db, "crypto")
        _seed_provider_invoice(db, "crypto", "p13-plisio-badsig", "order", oid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)

        body = {"txn_id": "p13-plisio-badsig", "status": "completed", "currency": "USDT_TRX", "verify_hash": "0" * 40}

        async def call_http():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                base_url="http://miniapp.test",
            ) as client:
                return await client.post("/api/webhooks/plisio", json=body)

        resp = asyncio.run(call_http())
        assert resp.status_code == 401 and "composite" not in resp.text.lower(), (
            "p13 api_plisio_webhook must check HMAC signature (401) before composite refusal"
        )
        assert SECRET_PLISIO_KEY not in resp.text + caplog.text
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group C: Manual order review (api_approve_order, api_reject_order,
#          cb_order_approve, cb_order_reject; findings.tsv:L190-192,L237) — 20 cases
# ---------------------------------------------------------------------------

MANUAL_CALLERS = ("web_approve", "web_reject", "tg_approve", "tg_reject")
MANUAL_MODES = (
    "custom_orig_composite",
    "pool_orig_composite",
    "custom_orig_legacy",
    "pool_orig_other_owner",
    "pool_orig_null",
)
MANUAL_CASES = [(caller, mode) for caller in MANUAL_CALLERS for mode in MANUAL_MODES]


@pytest.mark.parametrize("caller,mode", MANUAL_CASES, ids=[f"{c}-{m}" for c, m in MANUAL_CASES])
def test_p13_manual_review_originating_order(
    p13_templates, tmp_path_factory, tmp_path, monkeypatch, caplog, caller, mode
):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode, wallet_used=300)
        events = []
        monkeypatch.setattr(renewal_engine, "get_provider", _make_fake_provider(events, c.sid))

        for mname in (
            "claim_order",
            "release_order_claim",
            "reject_order",
            "add_wallet_credit",
            "approve_renewal_order",
            "apply_custom_config_renewal",
            "extend_pool_config_expiry",
            "log_admin_action",
        ):
            orig = getattr(db, mname)

            def obs(*a, _m=mname, _o=orig, **kw):
                events.append((_m, a, kw))
                return _o(*a, **kw)

            monkeypatch.setattr(db, mname, obs)

        before = dump(db)
        log = TelegramLog()
        resp = None

        if caller.startswith("web_"):
            web = load_admin_panel(tmp_path_factory.getbasetemp())
            monkeypatch.setattr(web.MAIN_TENANT, "db", db)

            async def obs_notify(*a, **kw):
                events.append(("web_notify", a, kw))

            monkeypatch.setattr(web, "notify_user", obs_notify)
            cookie = session_cookie(web.ADMIN_PANEL_SECRET, c.web_owner_id, "owner", "owner")
            action = "approve" if caller == "web_approve" else "reject"

            async def call_web():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=web.app, raise_app_exceptions=False),
                    base_url="http://panel.test",
                ) as client:
                    r = await client.post(
                        f"/api/orders/{oid}/{action}",
                        headers={"Cookie": f"panel_session={cookie}"},
                    )
                await drain_tasks()
                return r

            resp = asyncio.run(call_web())
        else:
            class Bot(RecordingBot):
                async def send_message(self, uid, text, **kw):
                    events.append(("bot_send", uid, text))
                    return await super().send_message(uid, text, **kw)

            class Call(FakeCallbackQuery):
                async def answer(self, text=None, show_alert=None, **kw):
                    events.append(("answer", self.from_user.id, text, show_alert))
                    return await super().answer(text, show_alert, **kw)

            prefix = "order_approve" if caller == "tg_approve" else "order_reject"
            fn_name = "cb_order_approve" if caller == "tg_approve" else "cb_order_reject"
            call = Call(log, FakeUser(OWNER), f"{prefix}:{oid}", FakeMessage(log, OWNER, caption="Synthetic receipt"))

            async def call_tg():
                router = handlers_admin.create_admin_router(db, is_main_bot=True)
                h, = [h for h in router.callback_query.handlers if h.callback.__name__ == fn_name]
                ok, _ = await h.check(call)
                assert ok
                await h.callback(call, Bot(log))

            asyncio.run(call_tg())

        if blocked:
            business = [e for e in events if e[0] != "answer"]
            assert business == [] and dump(db) == before, (
                f"p13 {caller} ({mode}) must refuse composite originating order before claim_order/reject_order/effects"
            )
            if caller.startswith("web_"):
                assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
                    f"p13 {caller} ({mode}) must return HTTP 403 with composite reason"
                )
                out_text = resp.text + caplog.text
            else:
                answers = [e for e in events if e[0] == "answer"]
                assert len(answers) == 1 and answers[0][3] is True and "composite" in (answers[0][2] or "").lower(), (
                    f"p13 {caller} ({mode}) must return explicit composite alert"
                )
                out_text = str(log.events) + caplog.text
            assert all(s not in out_text for s in (SECRET_RECEIPT, SECRET_CUSTOM_URL, SECRET_POOL_LINK, SECRET_PANEL_PASS))
            return

        if caller.startswith("web_"):
            assert resp.status_code == 200 and resp.json() == {"ok": True}, f"p13 {caller} permitted {mode} must succeed"
        if caller.endswith("_approve"):
            assert events[0][0] == "claim_order"
            assert db.get_order(oid)["status"] == "approved"
            assert db.get_wallet_credit(BUYER) == 2000
        else:
            assert events[0][0] == "reject_order"
            assert db.get_order(oid)["status"] == "rejected"
            assert db.get_wallet_credit(BUYER) == 2300
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group D: Mini App signed order invoice creation (P33, 7 routes; L193-199) — 30 cases
# ---------------------------------------------------------------------------

P33_BINDINGS = ("crypto", "abangateway", "blupal", "noapay", "extra", "custom", "card_auto")
P33_MODES = (
    "custom_orig_composite",
    "pool_orig_composite",
    "custom_orig_legacy",
    "pool_orig_other_owner",
)
P33_CASES = [(b, m) for b in P33_BINDINGS for m in P33_MODES]


def _configure_p33_gateways(db: database.Database, monkeypatch):
    for key in ("crypto", "abangateway", "blupal", "noapay"):
        db.set_setting(f"{key}_payment_enabled", "1")
    db.set_setting("card_to_card_auto_enabled", "1")
    db.create_card_to_card_card("0000-0000-0000-0013", "P13 Holder", "P13 Bank")
    db.create_custom_gateway("p13gw", "P13 Custom GW", {}, enabled=True)
    gateway = "zarinpal"
    assert gateway in extra_gateway_registry.GATEWAYS
    monkeypatch.setattr(extra_gateway_payment, "API_BASE_URL", "https://mini.example.invalid")
    for field in extra_gateway_registry.GATEWAYS[gateway]["fields"]:
        if field["required"]:
            db.set_setting(field["setting"], "1" if field["numeric"] else "synthetic-key")
    db.set_setting(extra_gateway_registry.enable_setting(gateway), "1")


def _p33_path(binding: str, oid: int) -> str:
    if binding == "extra":
        return f"/api/orders/{oid}/extra-invoice/zarinpal"
    if binding == "custom":
        return f"/api/orders/{oid}/custom-invoice/p13gw"
    if binding == "card_auto":
        return f"/api/orders/{oid}/card-auto-invoice"
    return f"/api/orders/{oid}/{binding}-invoice"


@pytest.mark.parametrize("binding,mode", P33_CASES, ids=[f"{b}-{m}" for b, m in P33_CASES])
def test_p13_miniapp_order_invoice_originating_order(
    p13_templates, tmp_path_factory, tmp_path, monkeypatch, caplog, binding, mode
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    monkeypatch.setattr(server, "main_db", db)
    try:
        _configure_p33_gateways(db, monkeypatch)
        oid, blocked = _create_renewal_for_mode(c, mode, wallet_used=300)
        events = []

        orig_upsert = database.Database.add_or_update_user

        def obs_upsert(self, *a, **kw):
            if self.db_path == db.db_path:
                events.append(("add_or_update_user", a))
            return orig_upsert(self, *a, **kw)

        monkeypatch.setattr(database.Database, "add_or_update_user", obs_upsert)

        expected_payload = {
            "crypto": {"invoice_url": "https://invoice.example.invalid/p13-crypto", "txn_id": "p13-txn"},
            "abangateway": {"payment_url": "https://invoice.example.invalid/p13-aban", "invoice_id": "p13-aban"},
            "blupal": {"payment_url": "https://invoice.example.invalid/p13-blupal", "invoice_id": "p13-blupal"},
            "noapay": {"payment_url": "https://invoice.example.invalid/p13-noapay", "invoice_token": "p13-noapay"},
            "custom": {"invoice_url": "https://invoice.example.invalid/p13-custom", "txn_id": "p13-custom"},
            "extra": {
                "gateway": "zarinpal",
                "invoice_id": 813,
                "payment_url": "https://invoice.example.invalid/p13-extra",
                "is_stars": False,
                "payable_amount": 700,
                "exact_amount_toman": None,
                "bot_url": None,
            },
        }
        for key in ("crypto", "abangateway", "blupal", "noapay", "custom", "extra"):
            fn_name = (
                f"_create_{key}_invoice_for"
                if key in ("crypto", "abangateway", "blupal", "noapay")
                else "_create_custom_gateway_invoice_for"
                if key == "custom"
                else "_create_extra_gateway_invoice"
            )

            async def fake_dispatch(*a, _k=key, **kw):
                events.append(("dispatch", _k))
                return dict(expected_payload[_k])

            monkeypatch.setattr(server, fn_name, fake_dispatch)

        orig_card = server._create_card_to_card_invoice_for

        def obs_card(*a, **kw):
            events.append(("card_reserve", a[1], a[2]))
            return orig_card(*a, **kw)

        monkeypatch.setattr(server, "_create_card_to_card_invoice_for", obs_card)
        monkeypatch.setattr(card_to_card_payment, "_random_offset", lambda digits: 13)

        before = dump(db)
        # Signed initData carries username="u5101"/first_name="U" (differs from template "buyer5101"/"Buyer")
        # so any add_or_update_user before refusal visibly mutates the users table!
        headers = {"X-Init-Data": _init_data(MAIN_TOKEN, BUYER)}

        async def call_http():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                base_url="http://miniapp.test",
            ) as client:
                return await client.post(_p33_path(binding, oid), headers=headers)

        resp = asyncio.run(call_http())
        if blocked:
            assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
                f"p13 P33 {binding} ({mode}) must refuse composite originating order with HTTP 403"
            )
            assert events == [] and dump(db) == before, (
                f"p13 P33 {binding} ({mode}) must refuse before add_or_update_user and gateway dispatch"
            )
            assert all(s not in resp.text + caplog.text for s in (SECRET_CUSTOM_URL, SECRET_POOL_LINK, SECRET_PANEL_PASS))
            return

        assert resp.status_code == 200, f"p13 P33 {binding} permitted {mode} must succeed: {resp.text}"
        assert events[0][0] == "add_or_update_user"
        if binding == "card_auto":
            assert events[1] == ("card_reserve", "order", oid)
            assert resp.json()["amount_toman"] > 0
        else:
            assert events[1] == ("dispatch", binding)
            assert resp.json() == expected_payload[binding]
    finally:
        db.close()


@pytest.mark.parametrize("auth_case", ("foreign_order", "bad_signature"))
def test_p13_miniapp_order_invoice_auth_boundaries(
    p13_templates, tmp_path_factory, tmp_path, monkeypatch, auth_case
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    monkeypatch.setattr(server, "main_db", db)
    try:
        _configure_p33_gateways(db, monkeypatch)
        oid, _ = _create_renewal_for_mode(c, "custom_orig_composite")
        if auth_case == "foreign_order":
            headers = {"X-Init-Data": _init_data(MAIN_TOKEN, OTHER)}
        else:
            headers = {"X-Init-Data": _init_data("wrong-token-for-sig", BUYER)}

        async def call_http():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                base_url="http://miniapp.test",
            ) as client:
                return await client.post(_p33_path("crypto", oid), headers=headers)

        resp = asyncio.run(call_http())
        if auth_case == "foreign_order":
            assert resp.status_code != 403 or "composite" not in resp.text.lower(), (
                "p13 P33 foreign caller must not receive composite disclosure"
            )
        else:
            assert resp.status_code == 401 and "composite" not in resp.text.lower(), (
                "p13 P33 invalid initData signature must fail 401 before composite check"
            )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Group E: All 37 _p34_blocked_invoice callers (findings.tsv:L200-236) — 148 cases
# ---------------------------------------------------------------------------

E_MODES = (
    "custom_orig_composite",
    "pool_orig_composite",
    "custom_orig_legacy",
    "pool_orig_other_owner",
)


# E1: User card-auto status callback (handlers_user.py:334) — 4 cases
@pytest.mark.parametrize("mode", E_MODES)
def test_p13_user_card_auto_origin(p13_templates, tmp_path, monkeypatch, caplog, mode):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        card = db.create_card_to_card_card("SYNTHETIC-P13-CARD", "Holder", "Bank")
        db.create_card_to_card_invoice(card, "wallet_topup", 999, OTHER, 150, 151, FUTURE)
        sibling = db.create_card_to_card_invoice(card, "order", c.sibling_allowed_oid, OTHER, 200, 201, "2000-01-01")
        iid = db.create_card_to_card_invoice(card, "order", oid, BUYER, 900, 901, "2000-01-01")

        before = dump(db)
        before_rows = _table_rows(db, "card_to_card_invoices")
        events = []

        real_expire = db.expire_stale_card_to_card_invoices

        def obs_expire():
            events.append(("expire",))
            return real_expire()

        monkeypatch.setattr(db, "expire_stale_card_to_card_invoices", obs_expire)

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

        if blocked:
            assert dump(db) == before and not any(e[0] == "expire" for e in events), (
                "p13 cb_check_card_auto must refuse composite originating order before stale expiry"
            )
            assert events == [("answer", BUYER, "composite_unsupported", True)], (
                "p13 cb_check_card_auto explicit composite refusal"
            )
            assert "SYNTHETIC-P13-CARD" not in str(log.events) + caplog.text
            return

        expected = {k: dict(v) for k, v in before_rows.items()}
        expected[sibling].update(status="manual_review", updated_at=NOW)
        expected[iid].update(status="manual_review", updated_at=NOW)
        assert _table_rows(db, "card_to_card_invoices") == expected, "p13 cb_check_card_auto permitted expiry preserved"
        assert [e[0] for e in events] == ["expire", "answer"]
        assert events[-1] == ("answer", BUYER, REVIEW, True)
    finally:
        db.close()


# E2: User provider check callbacks (handlers_user.py:923,960,997) — 12 cases
USER_PROVIDERS = ("abangateway", "blupal", "noapay")
USER_PROVIDER_CASES = [(p, m) for p in USER_PROVIDERS for m in E_MODES]


@pytest.mark.parametrize("provider,mode", USER_PROVIDER_CASES, ids=[f"{p}-{m}" for p, m in USER_PROVIDER_CASES])
def test_p13_user_provider_check_origin(p13_templates, tmp_path, monkeypatch, caplog, provider, mode):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        payment = importlib.import_module(f"{provider}_payment")
        client = importlib.import_module(f"{provider}_client")
        db.set_setting(f"{provider}_api_key", SECRET_API_KEY)
        _seed_decoy_id_100(db, provider)
        iid = _seed_provider_invoice(db, provider, "p13-user-tok", "order", oid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)

        before = dump(db)
        events = []
        remote_status = "NEW" if provider == "blupal" else "new"

        async def fake_remote(key, ext):
            events.append(("remote", key, ext))
            return {"status": remote_status}

        monkeypatch.setattr(client, "get_invoice", fake_remote)
        orig_tvf = payment.try_verify_and_finalize

        async def obs_tvf(d, row):
            events.append(("verify", d is db, row["id"]))
            return await orig_tvf(d, row)

        monkeypatch.setattr(payment, "try_verify_and_finalize", obs_tvf)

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

        if blocked:
            assert dump(db) == before and events == [("answer", BUYER, "composite_unsupported", True)], (
                f"p13 cb_check_{provider} must refuse composite originating order before progress and verifier"
            )
            assert SECRET_API_KEY not in str(log.events) + caplog.text
            return

        assert events[0] == ("answer", BUYER, USER_CHECK_PROGRESS, None), (
            f"p13 cb_check_{provider} permitted {mode} must emit progress ack"
        )
        assert events[1] == ("verify", True, iid)
        assert events[2] == ("remote", SECRET_API_KEY, "p13-user-tok")
        assert events[-1] == ("message", BUYER, USER_PENDING_TEXT)
    finally:
        db.close()


# E3: Admin provider check callbacks (handlers_admin.py:2194,2370,2563) — 12 cases
@pytest.mark.parametrize("provider,mode", USER_PROVIDER_CASES, ids=[f"{p}-{m}" for p, m in USER_PROVIDER_CASES])
def test_p13_admin_provider_check_origin(p13_templates, tmp_path, monkeypatch, caplog, provider, mode):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        payment = importlib.import_module(f"{provider}_payment")
        client = importlib.import_module(f"{provider}_client")
        db.set_setting(f"{provider}_api_key", SECRET_API_KEY)
        _seed_decoy_id_100(db, provider)
        iid = _seed_provider_invoice(db, provider, "p13-admin-tok", "order", oid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)

        before = dump(db)
        events = []
        remote_status = "NEW" if provider == "blupal" else "new"

        async def fake_remote(key, ext):
            events.append(("remote", key, ext))
            return {"status": remote_status}

        monkeypatch.setattr(client, "get_invoice", fake_remote)
        orig_tvf = payment.try_verify_and_finalize

        async def obs_tvf(d, row):
            events.append(("verify", d is db, row["id"]))
            return await orig_tvf(d, row)

        monkeypatch.setattr(payment, "try_verify_and_finalize", obs_tvf)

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

        if blocked:
            assert dump(db) == before and events == [("answer", OWNER, "composite_unsupported", True)], (
                f"p13 cb_check_{provider}_invoice must refuse composite originating order before progress and verifier"
            )
            assert SECRET_API_KEY not in str(log.events) + caplog.text
            return

        assert events[0] == ("answer", OWNER, ADMIN_CHECK_PROGRESS, None)
        assert events[1] == ("verify", True, iid)
        assert events[2] == ("remote", SECRET_API_KEY, "p13-admin-tok")
        assert events[-1] == ("message", OWNER, ADMIN_PENDING_TEXT)
    finally:
        db.close()


# E4: Mini App provider webhooks, IPN, status & custom return (6 callers) — 24 cases
MINIAPP_ROUTES = (
    "nowpayments_ipn",
    "noapay_webhook",
    "sms_forwarder",
    "card_auto_status",
    "custom_webhook",
    "custom_return",
)
MINIAPP_CASES = [(r, m) for r in MINIAPP_ROUTES for m in E_MODES]


@pytest.mark.parametrize("route,mode", MINIAPP_CASES, ids=[f"{r}-{m}" for r, m in MINIAPP_CASES])
def test_p13_miniapp_provider_routes_origin(
    p13_templates, tmp_path_factory, tmp_path, monkeypatch, caplog, route, mode
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    monkeypatch.setattr(server, "main_db", db)
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        events = []

        if route == "nowpayments_ipn":
            db.set_setting("nowpayments_ipn_secret", SECRET_WEBHOOK)
            iid = db.create_extra_invoice(
                "nowpayments", "order", oid, BUYER, 900,
                remote_id="remote-p13-ipn", order_number="p13-ipn-ord", meta={"payment_id": "old"},
            )
            before = dump(db)
            orig_merge = database.Database.merge_extra_invoice_meta

            def obs_merge(self, *a, **kw):
                if self.db_path == db.db_path:
                    events.append(("merge", a[0]))
                return orig_merge(self, *a, **kw)

            monkeypatch.setattr(database.Database, "merge_extra_invoice_meta", obs_merge)
            body = {"order_id": "p13-ipn-ord", "payment_id": 9913, "payment_status": "confirmed"}
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
            sig = hmac.new(SECRET_WEBHOOK.encode(), canonical, hashlib.sha512).hexdigest()

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post("/api/webhooks/nowpayments", json=body, headers={"x-nowpayments-sig": sig})

            resp = asyncio.run(call_http())
            if blocked:
                assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                    "p13 api_nowpayments_ipn must refuse composite originating order with 403"
                )
                assert events == [] and dump(db) == before, (
                    "p13 api_nowpayments_ipn must refuse composite originating order before metadata merge"
                )
                assert SECRET_WEBHOOK not in resp.text + caplog.text
                return
            assert resp.status_code == 200 and resp.json() == {"ok": True}
            assert events == [("merge", iid)]

        elif route == "noapay_webhook":
            db.set_setting("noapay_webhook_secret", SECRET_WEBHOOK)
            db.set_setting("noapay_api_key", SECRET_API_KEY)
            _seed_decoy_id_100(db, "noapay")
            iid = _seed_provider_invoice(db, "noapay", "p13-noa-tok", "order", oid, BUYER, status="pending", created=NOW, updated=NOW)
            before = dump(db)

            async def fake_remote(key, ext):
                events.append(("remote", key, ext))
                return {"status": "completed"}

            monkeypatch.setattr(server.noapay_payment.noapay_client, "get_invoice", fake_remote)
            orig_tvf = server.noapay_payment.try_verify_and_finalize

            async def obs_tvf(d, row):
                events.append(("verify", row["id"]))
                return await orig_tvf(d, row)

            monkeypatch.setattr(server.noapay_payment, "try_verify_and_finalize", obs_tvf)

            async def obs_complete(d, tenant, row):
                events.append(("complete", row["id"]))

            monkeypatch.setattr(server, "_complete_generic_gateway_payment", obs_complete)
            orig_log = database.Database.log_webhook_event

            def obs_log(self, *a, **kw):
                if self.db_path == db.db_path:
                    events.append(("log",))
                return orig_log(self, *a, **kw)

            monkeypatch.setattr(database.Database, "log_webhook_event", obs_log)

            body = {"invoice_token": "p13-noa-tok", "status": "completed"}
            raw = json.dumps(body, separators=(",", ":")).encode()
            sig = hmac.new(SECRET_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest()

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post("/api/webhooks/noapay", content=raw, headers={"X-Starbot-Signature": sig})

            resp = asyncio.run(call_http())
            if blocked:
                assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                    "p13 api_noapay_webhook must refuse composite originating order with 403"
                )
                assert events == [] and dump(db) == before, (
                    "p13 api_noapay_webhook must refuse composite originating order before verify/log/handoff"
                )
                assert SECRET_WEBHOOK not in resp.text + caplog.text and SECRET_API_KEY not in resp.text + caplog.text
                return
            assert resp.status_code == 200 and resp.json() == {"status": "ok"}
            assert [e[0] for e in events] == ["verify", "remote", "log", "complete"]

        elif route == "sms_forwarder":
            card = db.create_card_to_card_card("SYNTHETIC-P13-SMS", "Holder", "Bank")
            iid = db.create_card_to_card_invoice(card, "order", oid, BUYER, 900, 1113, FUTURE)
            db.set_setting("card_to_card_sms_webhook_token", SECRET_SMS_TOKEN)
            db.set_setting("card_to_card_sms_amount_unit", "rial")
            before = dump(db)

            orig_match = server.card_to_card_payment.match_and_complete

            def obs_match(d, *a, **kw):
                events.append(("match",))
                return orig_match(d, *a, **kw)

            monkeypatch.setattr(server.card_to_card_payment, "match_and_complete", obs_match)

            async def obs_complete(d, tenant, row):
                events.append(("complete", row["id"]))

            monkeypatch.setattr(server, "_complete_generic_gateway_payment", obs_complete)

            body = {"matched_amount": "۱۱٬۱۳۰", "sender": "bank", "body": "sms", "device_id": "dev1"}

            async def call_http():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                    base_url="http://miniapp.test",
                ) as client:
                    return await client.post(
                        "/api/webhooks/sms-forwarder", json=body, headers={"X-Webhook-Token": SECRET_SMS_TOKEN}
                    )

            resp = asyncio.run(call_http())
            if blocked:
                assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                    "p13 api_sms_forwarder_webhook must refuse composite originating order with 403"
                )
                assert events == [] and dump(db) == before, (
                    "p13 api_sms_forwarder_webhook must refuse composite originating order before match/handoff"
                )
                assert SECRET_SMS_TOKEN not in resp.text + caplog.text
                return
            assert resp.status_code == 200 and resp.json() == {"status": "ok"}
            assert [e[0] for e in events] == ["match", "complete"]
            assert db.get_card_to_card_invoice(iid)["status"] == "completed"

        elif route == "card_auto_status":
            card = db.create_card_to_card_card("SYNTHETIC-P13-STAT", "Holder", "Bank")
            iid = db.create_card_to_card_invoice(card, "order", oid, BUYER, 900, 1114, FUTURE)
            before = dump(db)

            for mname in ("add_or_update_user", "expire_stale_card_to_card_invoices"):
                orig = getattr(database.Database, mname)

                def obs(self, *a, _m=mname, _o=orig, **kw):
                    if self.db_path == db.db_path:
                        events.append((_m,))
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
            if blocked:
                assert resp.status_code == 403 and "composite" in resp.json().get("detail", "").lower(), (
                    "p13 api_card_auto_invoice_status must refuse composite originating order before upsert/expiry"
                )
                assert events == [] and dump(db) == before, (
                    "p13 api_card_auto_invoice_status must refuse composite originating order before upsert/expiry"
                )
                return
            assert resp.status_code == 200 and resp.json() == {"status": "pending", "amount_toman": 1114}
            assert [e[0] for e in events] == ["add_or_update_user", "expire_stale_card_to_card_invoices"]

        else:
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
            gid = db.create_custom_gateway("p13gw", "P13 GW", gw_cfg, enabled=True)
            iid = db.create_custom_gateway_invoice(gid, "p13-custom-txn", "order", oid, BUYER, 900)
            before = dump(db)

            orig_log = database.Database.log_webhook_event

            def obs_log(self, *a, **kw):
                if self.db_path == db.db_path:
                    events.append(("log",))
                return orig_log(self, *a, **kw)

            monkeypatch.setattr(database.Database, "log_webhook_event", obs_log)

            async def fake_http(method, url, headers, body_type, body):
                events.append(("remote", method, url))
                return {"result": {"state": "paid", "amount": 891}}

            monkeypatch.setattr(server.payment_engine, "_http_request", fake_http)

            async def obs_complete(d, tenant, row):
                events.append(("complete", row["id"]))

            monkeypatch.setattr(server, "_complete_generic_gateway_payment", obs_complete)

            if route == "custom_webhook":
                body = {"txn": "p13-custom-txn", "status": "paid", "amount": 891}
                raw = json.dumps(body, separators=(",", ":")).encode()
                sig = hmac.new(SECRET_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest()

                async def call_http():
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=server.app, raise_app_exceptions=False),
                        base_url="http://miniapp.test",
                    ) as client:
                        return await client.post("/api/webhooks/custom/p13gw", content=raw, headers={"X-Signature": sig})

                resp = asyncio.run(call_http())
                if blocked:
                    assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                        "p13 api_custom_gateway_webhook must refuse composite originating order before log/complete"
                    )
                    assert events == [] and dump(db) == before, (
                        "p13 api_custom_gateway_webhook must refuse composite originating order before log/complete"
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
                        return await client.get("/api/pay/custom/p13gw/return?txn=p13-custom-txn&code=ok")

                resp = asyncio.run(call_http())
                if blocked:
                    assert resp.status_code == 403 and resp.json() == {"detail": "composite_unsupported"}, (
                        "p13 api_custom_gateway_return must refuse composite originating order before remote verify"
                    )
                    assert events == [] and dump(db) == before, (
                        "p13 api_custom_gateway_return must refuse composite originating order before remote verify"
                    )
                    assert SECRET_WEBHOOK not in resp.text + caplog.text
                    return
                assert resp.status_code == 200 and "پرداخت شما تایید شد" in resp.text
                assert [e[0] for e in events] == ["remote", "complete"]
                assert db.get_custom_gateway_invoice(iid)["status"] == "completed"
    finally:
        db.close()


# E5: Provider DB maintenance (12 callers across 4 providers) — 48 cases
MAINT_PROVIDERS = ("crypto", "abangateway", "blupal", "noapay")
MAINT_OPS = ("expire", "purge", "cancel")
MAINT_CASES = [(p, op, m) for p in MAINT_PROVIDERS for op in MAINT_OPS for m in E_MODES]


@pytest.mark.parametrize("provider,op,mode", MAINT_CASES, ids=[f"{p}-{op}-{m}" for p, op, m in MAINT_CASES])
def test_p13_provider_db_maintenance_origin(p13_templates, tmp_path, monkeypatch, caplog, provider, op, mode):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        table = f"{provider}_invoices"
        _seed_decoy_id_100(db, provider)
        init_status = "expired" if op == "purge" else "pending"
        selected = _seed_provider_invoice(db, provider, "p13-maint-sel", "order", oid, BUYER, status=init_status, created=OLD, updated=OLD, expires=OLD)
        sibling = _seed_provider_invoice(db, provider, "p13-maint-sib", "order", c.sibling_allowed_oid, OTHER, status=init_status, created=OLD, updated=OLD, expires=OLD)
        before = dump(db)
        before_rows = _table_rows(db, table)
        caplog.set_level(logging.WARNING)

        if op == "expire":
            getattr(db, f"expire_stale_{provider}_invoices")()
            after_rows = _table_rows(db, table)
            assert _non_table(dump(db), table) == _non_table(before, table)
            assert after_rows[sibling]["status"] == "expired", f"p13 expire_stale_{provider}_invoices must expire eligible sibling"
            if blocked:
                assert after_rows[selected] == before_rows[selected], (
                    f"p13 expire_stale_{provider}_invoices must protect composite originating order row"
                )
                assert "composite" in caplog.text.lower(), (
                    f"p13 expire_stale_{provider}_invoices must log composite exclusion diagnostic"
                )
            else:
                assert after_rows[selected]["status"] == "expired", (
                    f"p13 expire_stale_{provider}_invoices must expire allowed {mode} row"
                )
        elif op == "purge":
            getattr(db, f"purge_old_{provider}_invoices")(days=7)
            after_rows = _table_rows(db, table)
            assert _non_table(dump(db), table) == _non_table(before, table)
            assert sibling not in after_rows, f"p13 purge_old_{provider}_invoices must purge eligible sibling"
            if blocked:
                assert after_rows.get(selected) == before_rows[selected], (
                    f"p13 purge_old_{provider}_invoices must protect composite originating order row"
                )
                assert "composite" in caplog.text.lower(), (
                    f"p13 purge_old_{provider}_invoices must log composite exclusion diagnostic"
                )
            else:
                assert selected not in after_rows, (
                    f"p13 purge_old_{provider}_invoices must purge allowed {mode} row"
                )
        else:
            fn = getattr(db, f"cancel_and_delete_{provider}_invoice")
            if blocked:
                with pytest.raises(ValueError, match="(?i)composite"):
                    fn(selected)
                assert dump(db) == before, (
                    f"p13 cancel_and_delete_{provider}_invoice must refuse composite originating order before DELETE"
                )
            else:
                fn(selected)
                after_rows = _table_rows(db, table)
                assert selected not in after_rows and after_rows[sibling] == before_rows[sibling], (
                    f"p13 cancel_and_delete_{provider}_invoice must delete allowed {mode} row only"
                )
    finally:
        db.close()


def _flat_callbacks(markup) -> list[str]:
    out = []
    for row in getattr(markup, "inline_keyboard", []):
        for btn in row:
            if btn.callback_data:
                out.append(btn.callback_data)
    return out


# E6: Admin provider list/view/cancel callbacks (12 callers across 4 providers) — 48 cases
ADMIN_OPS = ("list", "view", "cancel")
ADMIN_CASES = [(p, op, m) for p in MAINT_PROVIDERS for op in ADMIN_OPS for m in E_MODES]


@pytest.mark.parametrize("provider,op,mode", ADMIN_CASES, ids=[f"{p}-{op}-{m}" for p, op, m in ADMIN_CASES])
def test_p13_admin_provider_list_view_cancel_origin(p13_templates, tmp_path, monkeypatch, caplog, provider, op, mode):
    c = _open_db(p13_templates, tmp_path, monkeypatch, variant="v1")
    db = c.db
    try:
        oid, blocked = _create_renewal_for_mode(c, mode)
        table = f"{provider}_invoices"
        _seed_decoy_id_100(db, provider)
        selected = _seed_provider_invoice(db, provider, "p13-adm-sel", "order", oid, BUYER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
        sibling = _seed_provider_invoice(db, provider, "p13-adm-sib", "order", c.sibling_allowed_oid, OTHER, status="pending", created=NOW, updated=NOW, expires=FUTURE)
        stale_comp = None
        if op == "list":
            stale_comp = _seed_provider_invoice(db, provider, "p13-adm-stale", "order", oid, BUYER, status="pending", created=OLD, updated=OLD, expires=OLD)

        before_rows = _table_rows(db, table)
        snapshot = dump(db)
        events = []
        caplog.set_level(logging.WARNING)

        # Permissive DB cancel in blocked mode so callback guard cannot be masked by DB guard.
        cancel_method = f"cancel_and_delete_{provider}_invoice"
        orig_cancel = getattr(db, cancel_method)

        def obs_cancel(inv_id):
            events.append(("delete", inv_id))
            if blocked:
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

        if op == "list":
            cb_data = f"adm_{provider}_payments"
            fn_name = f"cb_admin_{provider}_payments"
        elif op == "view":
            cb_data = f"view_{provider}_invoice:{selected}"
            fn_name = f"cb_view_{provider}_invoice"
        else:
            cb_data = f"cancel_{provider}_invoice:{selected}"
            fn_name = f"cb_cancel_{provider}_invoice"

        call = SimpleNamespace(from_user=actor, data=cb_data, message=Message(), answer=answer)

        async def invoke():
            router = handlers_admin.create_admin_router(db, is_main_bot=True)
            h, = [h for h in router.callback_query.handlers if h.callback.__name__ == fn_name]
            ok, _ = await h.check(call)
            assert ok
            await h.callback(call)

        asyncio.run(invoke())

        if op == "list":
            edits = [e for e in events if e[0] == "edit"]
            assert len(edits) == 1
            cb_datas = edits[0][2]
            assert f"view_{provider}_invoice:{sibling}" in cb_datas, (
                f"p13 {fn_name} must render eligible sibling invoice"
            )
            if blocked:
                assert f"view_{provider}_invoice:{selected}" not in cb_datas and f"cancel_{provider}_invoice:{selected}" not in cb_datas, (
                    f"p13 {fn_name} must exclude composite originating order invoice from rendered list"
                )
                assert any(
                    r.funcName == fn_name and "composite" in r.getMessage().lower()
                    for r in caplog.records
                ), f"p13 {fn_name} must emit composite exclusion diagnostic"
                assert _table_rows(db, table)[stale_comp] == before_rows[stale_comp], (
                    f"p13 {fn_name} housekeeping preserves stale composite originating order invoice"
                )
            else:
                assert f"view_{provider}_invoice:{selected}" in cb_datas, (
                    f"p13 {fn_name} must include allowed {mode} invoice in rendered list"
                )
        elif blocked:
            assert _table_rows(db, table) == before_rows and events == [
                ("answer", OWNER, "composite_unsupported", {"show_alert": True})
            ], f"p13 {fn_name} must refuse composite originating order before render/DELETE"
            assert "p13-adm-sel" not in str(events) + caplog.text and "https://" not in str(events) + caplog.text
        elif op == "view":
            assert [e[0] for e in events] == ["edit", "answer"]
            assert f"#{selected}" in events[0][1] and f"cancel_{provider}_invoice:{selected}" in events[0][2], (
                f"p13 {fn_name} must render allowed {mode} invoice detail"
            )
            assert _table_rows(db, table) == before_rows
        else:
            assert events[0] == ("delete", selected) and events[1] == ("answer", OWNER, CANCEL_OK_TEXT, {})
            assert selected not in _table_rows(db, table) and sibling in _table_rows(db, table), (
                f"p13 {fn_name} must cancel and delete allowed {mode} invoice"
            )
            edits = [e for e in events if e[0] == "edit"]
            assert len(edits) == 1 and f"view_{provider}_invoice:{sibling}" in edits[0][2]
        assert _non_table(dump(db), table) == _non_table(snapshot, table)
    finally:
        db.close()
