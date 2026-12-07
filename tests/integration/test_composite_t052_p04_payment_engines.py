"""T052-P04 orchestrator-owned regression tests: legacy payment-provider engines.

Covers:
1. create_invoice_for (abangateway, blupal, noapay, crypto) and card_to_card_payment.create_invoice:
   - Composite order (explicit, product, custom product, Finding 1/2 bank reverse orders.config_id)
     and compact secondary multi-item reseller_request refused BEFORE existing-invoice reuse,
     API key/rate/card lookup, remote I/O, or DB writes, with sanitized diagnostics.
   - Allowed controls: wallet_topup numeric collision, Finding 5 cross-owner reverse origin,
     non-fixed volume_credit reseller_request, and pre-migration schema without service_kind.
2. try_verify_and_finalize (abangateway, blupal, noapay):
   - Composite order (including already-completed status and Finding 1/2 bank reverse origin) and
     compact secondary multi-item reseller_request refused BEFORE status shortcut, API key check,
     remote get_invoice/verify_invoice, or DB status/claim writes, returning
     'error:composite_unsupported' with sanitized diagnostics.
   - Allowed controls: wallet_topup collision, Finding 5 cross-owner reverse origin, non-fixed
     reseller_request, and pre-migration schema.
3. finalize_paid_order (abangateway, blupal, noapay):
   - Finding 1/2 bank renewal with configs.order_id IS NULL and same-owner reverse orders.config_id
     composite refused BEFORE status shortcut, claim_order, renewal execution, or notifications
     (returning 'composite_unsupported').
   - Finding 5 cross-owner reverse origin and pre-migration stock order permitted.
4. card_to_card_payment.match_and_complete:
   - Matching a pending composite order (Finding 1/2 bank reverse origin) or compact secondary
     multi-item reseller_request invoice refuses BEFORE complete_card_to_card_invoice with
     CardToCardError('composite_unsupported') and sanitized diagnostics.
   - Allowed controls (wallet_topup numeric collision, Finding 5 cross-owner reverse origin)
     complete normally.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import logging
from pathlib import Path

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

import abangateway_client
import abangateway_payment
import blupal_client
import blupal_payment
import card_to_card_payment
from composite import migrations
import crypto_payment
import database
import noapay_client
import noapay_payment
import plisio_client
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 7101
OTHER = 7102

SECRET_API_KEY = "p04-secret-api-key"
SECRET_CARD = "6037-9999-0000-7101"
SECRET_ORDER_NAME = "p04-secret-order-title"
SECRET_REMOTE_ID = "p04-secret-remote-tok"
SECRET_SMS_BODY = "p04-secret-sms-body"
SECRET_PAY_URL = "https://pay.example.invalid/p04-secret"


def _init_db(tmp_path: Path, *, migrated: bool, add_ccp_kind: bool = False) -> database.Database:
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
            expected_release="001-composite-subscriptions-t052-p04",
        )
        db = database.Database(str(db_path))
        if add_ccp_kind:
            with db._get_conn() as conn:
                conn.execute("ALTER TABLE custom_config_products ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
    db.add_or_update_user(BUYER, "buyer7101", "Buyer")
    db.add_or_update_user(OTHER, "other7102", "Other")
    return db


def _seed_scenario(db: database.Database, scenario: str, *, migrated: bool) -> tuple[str, int, bool]:
    """Create a typed (kind, ref_id) and return (kind, ref_id, expected_blocked)."""
    cat = db.add_category("P04 Cat")
    p_leg = db.add_product(cat, "Legacy Product P04", 1000, duration_days=30)
    p_comp = db.add_product(cat, "Composite Product P04", 2000, duration_days=30)
    sid = db.add_panel_server("Panel P04", "3xui", "https://panel.example.invalid", "u", "p04-panel-pass")
    ccp_comp = db.create_custom_config_product("Composite CCP P04", sid, flat_price_per_gb=100)
    if migrated:
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (p_leg,))
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p_comp,))
            if scenario == "custom_product_composite":
                conn.execute("UPDATE custom_config_products SET service_kind='composite' WHERE id=?", (ccp_comp,))

    if scenario == "order_explicit_composite":
        oid = db.create_order(BUYER, p_leg, 1000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?", (oid,))
        return "order", oid, True

    if scenario == "order_product_composite":
        oid = db.create_order(BUYER, p_comp, 2000)
        return "order", oid, True

    if scenario == "custom_product_composite":
        oid = db.create_custom_config_order(
            BUYER, 10, "p04_custom", sid, 1500, custom_product_id=ccp_comp, custom_duration_days=30
        )
        return "order", oid, True

    if scenario in ("bank_reverse_origin_same_owner", "bank_reverse_origin_other_owner"):
        orig_owner = BUYER if scenario == "bank_reverse_origin_same_owner" else OTHER
        orig_oid = db.create_order(orig_owner, p_leg, 1000)
        db.add_configs(p_leg, ["vless://p04-bank-reverse-link"])
        with db._get_conn() as conn:
            cfg_id = conn.execute("SELECT id FROM configs WHERE product_id=? LIMIT 1", (p_leg,)).fetchone()["id"]
            conn.execute(
                "UPDATE orders SET status='approved', service_kind='composite', config_id=? WHERE id=?",
                (cfg_id, orig_oid),
            )
            conn.execute(
                "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=NULL, expires_at='2030-01-01T00:00:00' WHERE id=?",
                (BUYER, cfg_id),
            )
        ren_oid = db.create_renewal_order(BUYER, "config", cfg_id, "full", 0, 30, 1200)
        return "order", ren_oid, (scenario == "bank_reverse_origin_same_owner")

    if scenario in ("reseller_multiitem_secondary", "reseller_nonfixed_allowed"):
        items = [{"product_id": p_leg, "quantity": 1}, {"product_id": p_comp, "quantity": 2}]
        req_text = f"note [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"
        is_fixed = scenario == "reseller_multiitem_secondary"
        rid = db.create_reseller_request(
            BUYER,
            0 if is_fixed else 10,
            req_text,
            supply_model="fixed_product" if is_fixed else "volume_credit",
            supply_product_id=p_leg if is_fixed else p_comp,
            supply_qty=1,
            bot_choice="none",
        )
        return "reseller_request", rid, is_fixed

    if scenario == "wallet_topup_collision":
        oid = db.create_order(BUYER, p_comp, 2000)
        topup_id = db.create_topup(BUYER, 1000)
        assert topup_id == oid
        return "wallet_topup", topup_id, False

    if scenario == "premigration_order":
        db.add_configs(p_leg, ["vless://p04-premig-link"])
        oid = db.create_order(BUYER, p_leg, 1000)
        return "order", oid, False

    raise ValueError(scenario)


# ---------------------------------------------------------------------------
# 1. Invoice creation across all 5 legacy payment modules
# ---------------------------------------------------------------------------

CREATE_PROVIDERS = ("abangateway", "blupal", "noapay", "crypto", "card_to_card")
CREATE_SCENARIOS = (
    "order_explicit_composite",
    "order_product_composite",
    "custom_product_composite",
    "bank_reverse_origin_same_owner",
    "reseller_multiitem_secondary",
    "bank_reverse_origin_other_owner",
    "reseller_nonfixed_allowed",
    "wallet_topup_collision",
    "premigration_order",
)


@pytest.mark.parametrize("provider", CREATE_PROVIDERS)
@pytest.mark.parametrize("scenario", CREATE_SCENARIOS)
def test_legacy_payment_create_invoice_guards(tmp_path, monkeypatch, caplog, provider, scenario):
    migrated = scenario != "premigration_order"
    db = _init_db(tmp_path, migrated=migrated, add_ccp_kind=(scenario == "custom_product_composite"))
    try:
        kind, ref_id, blocked = _seed_scenario(db, scenario, migrated=migrated)
        remote_calls = []

        if provider == "abangateway":
            db.set_setting("abangateway_api_key", SECRET_API_KEY)
            db.set_setting("abangateway_payment_enabled", "1")
            monkeypatch.setattr(abangateway_payment, "API_BASE_URL", "https://shop.example.invalid")

            async def fake_create(**kw):
                remote_calls.append(kw)
                return {"invoice_id": SECRET_REMOTE_ID, "payment_url": SECRET_PAY_URL, "payable_rial": 10000}

            monkeypatch.setattr(abangateway_client, "create_invoice", fake_create)
            err_cls = abangateway_payment.AbanGatewayPaymentError
            invoke = lambda: asyncio.run(
                abangateway_payment.create_invoice_for(
                    db, "main", BUYER, kind, ref_id, 1000, SECRET_ORDER_NAME
                )
            )
        elif provider == "blupal":
            db.set_setting("blupal_api_key", SECRET_API_KEY)
            db.set_setting("blupal_payment_enabled", "1")

            async def fake_create(**kw):
                remote_calls.append(kw)
                return {"invoice_id": SECRET_REMOTE_ID, "payment_link": SECRET_PAY_URL, "final_amount": 10000}

            monkeypatch.setattr(blupal_client, "create_invoice", fake_create)
            err_cls = blupal_payment.BluPalPaymentError
            invoke = lambda: asyncio.run(
                blupal_payment.create_invoice_for(
                    db, "main", BUYER, kind, ref_id, 1000, SECRET_ORDER_NAME
                )
            )
        elif provider == "noapay":
            db.set_setting("noapay_api_key", SECRET_API_KEY)
            db.set_setting("noapay_payment_enabled", "1")
            db.set_setting("noapay_rate_toman_per_star", "100")
            monkeypatch.setattr(noapay_payment, "API_BASE_URL", "https://shop.example.invalid")

            async def fake_create(**kw):
                remote_calls.append(kw)
                return {"invoice_token": SECRET_REMOTE_ID, "payment_url": SECRET_PAY_URL, "total_toman": 1050}

            monkeypatch.setattr(noapay_client, "create_invoice", fake_create)
            err_cls = noapay_payment.NoapayPaymentError
            invoke = lambda: asyncio.run(
                noapay_payment.create_invoice_for(
                    db, "main", BUYER, kind, ref_id, 1000, SECRET_ORDER_NAME
                )
            )
        elif provider == "crypto":
            db.set_setting("plisio_api_key", SECRET_API_KEY)
            db.set_setting("crypto_payment_enabled", "1")
            db.set_setting("usd_to_toman_rate", "500")
            monkeypatch.setattr(crypto_payment, "API_BASE_URL", "https://shop.example.invalid")

            async def fake_create(**kw):
                remote_calls.append(kw)
                return {"txn_id": SECRET_REMOTE_ID, "invoice_url": SECRET_PAY_URL}

            monkeypatch.setattr(plisio_client, "create_invoice", fake_create)
            err_cls = crypto_payment.CryptoPaymentError
            invoke = lambda: asyncio.run(
                crypto_payment.create_invoice_for(
                    db, "main", BUYER, kind, ref_id, 1000, SECRET_ORDER_NAME
                )
            )
        else:
            db.create_card_to_card_card(SECRET_CARD, "Holder", "Bank")
            monkeypatch.setattr(card_to_card_payment, "_random_offset", lambda d: 234)
            err_cls = card_to_card_payment.CardToCardError
            invoke = lambda: card_to_card_payment.create_invoice(db, kind, ref_id, BUYER, 1000)

        # Even if a stale pending invoice already exists for a composite ref, creation must refuse before reuse!
        if blocked:
            if provider == "abangateway":
                db.create_abangateway_invoice("preexisting", kind, ref_id, BUYER, 1000, 10000, 10000, SECRET_PAY_URL)
            elif provider == "blupal":
                db.create_blupal_invoice("preexisting", kind, ref_id, BUYER, 1000, 10000, 10000, SECRET_PAY_URL)
            elif provider == "noapay":
                db.create_noapay_invoice("preexisting", kind, ref_id, BUYER, 1000, 10, 1050, SECRET_PAY_URL)
            elif provider == "crypto":
                db.create_crypto_invoice("preexisting", kind, ref_id, BUYER, 1000, 2.0, SECRET_PAY_URL)
            else:
                card = db.pick_next_card_to_card_card()
                db.create_card_to_card_invoice(card["id"], kind, ref_id, BUYER, 1000, 1111, "2099-01-01T00:00:00")

        before = dump(db)
        caplog.set_level(logging.WARNING)
        if blocked:
            with pytest.raises(err_cls, match="composite_unsupported"):
                invoke()
            assert remote_calls == []
            assert dump(db) == before
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_API_KEY, SECRET_CARD, SECRET_ORDER_NAME, SECRET_REMOTE_ID, SECRET_PAY_URL):
                assert secret not in caplog.text
        else:
            res = invoke()
            assert isinstance(res, dict)
            if provider != "card_to_card":
                assert len(remote_calls) == 1
            else:
                assert res["amount_toman"] == 1234
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. try_verify_and_finalize (abangateway, blupal, noapay)
# ---------------------------------------------------------------------------

VERIFY_PROVIDERS = ("abangateway", "blupal", "noapay")
VERIFY_SCENARIOS = (
    "order_explicit_composite",
    "bank_reverse_origin_same_owner",
    "reseller_multiitem_secondary",
    "bank_reverse_origin_other_owner",
    "reseller_nonfixed_allowed",
    "wallet_topup_collision",
    "premigration_order",
)


@pytest.mark.parametrize("provider", VERIFY_PROVIDERS)
@pytest.mark.parametrize("scenario", VERIFY_SCENARIOS)
@pytest.mark.parametrize("initial_status", ["pending", "completed"])
def test_legacy_payment_try_verify_guards(tmp_path, monkeypatch, caplog, provider, scenario, initial_status):
    migrated = scenario != "premigration_order"
    db = _init_db(tmp_path, migrated=migrated)
    try:
        kind, ref_id, blocked = _seed_scenario(db, scenario, migrated=migrated)
        payment_mod = importlib.import_module(f"{provider}_payment")
        client_mod = importlib.import_module(f"{provider}_client")
        db.set_setting(f"{provider}_api_key", SECRET_API_KEY)

        if provider == "abangateway":
            iid = db.create_abangateway_invoice(SECRET_REMOTE_ID, kind, ref_id, BUYER, 1000, 10000, 10000, SECRET_PAY_URL)
            if initial_status == "completed":
                db.update_abangateway_invoice_status(SECRET_REMOTE_ID, "completed")
            inv = db.get_abangateway_invoice(iid)
            paid_status = "paid"
        elif provider == "blupal":
            iid = db.create_blupal_invoice(SECRET_REMOTE_ID, kind, ref_id, BUYER, 1000, 10000, 10000, SECRET_PAY_URL)
            if initial_status == "completed":
                db.update_blupal_invoice_status(SECRET_REMOTE_ID, "completed")
            inv = db.get_blupal_invoice(iid)
            paid_status = "PAID"
        else:
            iid = db.create_noapay_invoice(SECRET_REMOTE_ID, kind, ref_id, BUYER, 1000, 10, 1050, SECRET_PAY_URL)
            if initial_status == "completed":
                db.update_noapay_invoice_status(SECRET_REMOTE_ID, "completed")
            inv = db.get_noapay_invoice(iid)
            paid_status = "completed"

        remote_calls = []

        async def fake_get(api_key, ext_id):
            remote_calls.append(("get", api_key, ext_id))
            return {"status": paid_status}

        async def fake_verify(api_key, ext_id):
            remote_calls.append(("verify", api_key, ext_id))

        monkeypatch.setattr(client_mod, "get_invoice", fake_get)
        if provider == "abangateway":
            monkeypatch.setattr(client_mod, "verify_invoice", fake_verify)

        before = dump(db)
        caplog.set_level(logging.WARNING)
        outcome = asyncio.run(payment_mod.try_verify_and_finalize(db, inv))

        if blocked:
            assert outcome == "error:composite_unsupported"
            assert remote_calls == []
            assert dump(db) == before
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_API_KEY, SECRET_REMOTE_ID, SECRET_PAY_URL):
                assert secret not in outcome + caplog.text
        elif initial_status == "completed":
            assert outcome == "already_delivered"
            assert remote_calls == []
            assert dump(db) == before
            assert "composite" not in caplog.text.lower()
        else:
            assert outcome == "verified_now"
            assert remote_calls[0] == ("get", SECRET_API_KEY, SECRET_REMOTE_ID)
            if provider == "abangateway":
                assert remote_calls[1] == ("verify", SECRET_API_KEY, SECRET_REMOTE_ID)
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. finalize_paid_order: Finding 1/2 bank reverse origin & Finding 5 cross-owner
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("provider", VERIFY_PROVIDERS)
@pytest.mark.parametrize("scenario", ["bank_reverse_origin_same_owner", "bank_reverse_origin_other_owner"])
@pytest.mark.parametrize("prior_approved", [False, True])
def test_finalize_paid_order_bank_reverse_origin(tmp_path, caplog, provider, scenario, prior_approved):
    db = _init_db(tmp_path, migrated=True)
    try:
        _, oid, blocked = _seed_scenario(db, scenario, migrated=True)
        if prior_approved:
            db.approve_renewal_order(oid)
        payment_mod = importlib.import_module(f"{provider}_payment")

        sent = []
        notified = []

        class Bot:
            async def send_message(self, uid, text):
                sent.append((uid, text))

        async def notify(bot, order_id):
            notified.append(order_id)

        before = dump(db)
        caplog.set_level(logging.WARNING)
        res = asyncio.run(payment_mod.finalize_paid_order(db, Bot(), oid, notify))

        if blocked:
            assert res == "composite_unsupported"
            assert dump(db) == before
            assert sent == [] and notified == []
            assert "composite_unsupported" in caplog.text
            assert "vless://p04-bank-reverse-link" not in res + caplog.text
        elif prior_approved:
            assert res == "✅ این سفارش قبلاً بررسی و تحویل داده شده است."
            assert dump(db) == before
            assert sent == [] and notified == []
        else:
            assert res == "✅ سرویس شما با موفقیت تمدید شد."
            assert db.get_order(oid)["status"] == "approved"
            assert len(sent) == 1 and notified == [oid]
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. card_to_card_payment.match_and_complete
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "scenario",
    [
        "bank_reverse_origin_same_owner",
        "reseller_multiitem_secondary",
        "bank_reverse_origin_other_owner",
        "wallet_topup_collision",
        "premigration_order",
    ],
)
def test_card_to_card_match_and_complete_guards(tmp_path, caplog, scenario):
    migrated = scenario != "premigration_order"
    db = _init_db(tmp_path, migrated=migrated)
    try:
        kind, ref_id, blocked = _seed_scenario(db, scenario, migrated=migrated)
        card_id = db.create_card_to_card_card(SECRET_CARD, "Holder", "Bank")
        iid = db.create_card_to_card_invoice(card_id, kind, ref_id, BUYER, 1000, 1345, "2099-01-01T00:00:00")
        before = dump(db)
        caplog.set_level(logging.WARNING)

        if blocked:
            with pytest.raises(card_to_card_payment.CardToCardError, match="composite_unsupported"):
                card_to_card_payment.match_and_complete(
                    db, 1345, sender="+98-bank", body=SECRET_SMS_BODY, device_id="dev1"
                )
            assert dump(db) == before
            assert db.get_card_to_card_invoice(iid)["status"] == "pending"
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_CARD, SECRET_SMS_BODY):
                assert secret not in caplog.text
        else:
            row = card_to_card_payment.match_and_complete(
                db, 1345, sender="+98-bank", body=SECRET_SMS_BODY, device_id="dev1"
            )
            assert row is not None and row["id"] == iid and row["status"] == "completed"
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()
