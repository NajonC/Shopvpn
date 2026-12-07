"""T052-P05 orchestrator-owned regression tests: extra_gateway_payment.py guards.

Covers Finding 1 & 2 (originating-purchase composite identification, including
bank configs with configs.order_id IS NULL pointing back through same-owner
orders.config_id, and custom configs whose originating purchase is composite),
Finding 5 (cross-owner former-owner origin allowed controls, including after
transfer_custom_config), compact multi-item fixed reseller requests, non-fixed
reseller requests, wallet collisions, pre-migration schemas without service_kind,
authority/opaque foreign refusal, and secret non-disclosure across all 8
behavioral entry points in extra_gateway_payment.py:
  1. create_invoice_for
  2. ref_still_payable
  3. check_invoice
  4. process_invoice
  5. deliver
  6. _finalize_reseller
  7. process_stars_payment
  8. poll_loop
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

from composite import migrations
import database
import extra_gateway_payment as egp
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 7201
OTHER = 7202

SECRET_MERCHANT = "p05-secret-merchant-id"
SECRET_PAY_URL = "https://pay.example.invalid/p05-secret"
SECRET_REMOTE = "p05-secret-remote-id"
SECRET_CHARGE = "p05-secret-stars-charge"
SECRET_ORDER_NAME = "p05-secret-order-title"
SECRET_REQ_TEXT = "p05-secret-reseller-note"


def _build_template(tpl_dir: Path, *, migrated: bool) -> Path:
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
            expected_release="001-composite-subscriptions-t052-p05",
        )
        db = database.Database(str(db_path))
    db.add_or_update_user(BUYER, "buyer7201", "Buyer")
    db.add_or_update_user(OTHER, "other7202", "Other")
    with db._get_conn() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    return db_path


@pytest.fixture(scope="module")
def p05_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p05_templates")
    return {
        "migrated": _build_template(root / "migrated", migrated=True),
        "premigration": _build_template(root / "premigration", migrated=False),
    }


def _open_db(p05_templates, tmp_path: Path, *, migrated: bool) -> database.Database:
    src = p05_templates["migrated" if migrated else "premigration"]
    dst = tmp_path / ("migrated.db" if migrated else "premigration.db")
    shutil.copyfile(src, dst)
    return database.Database(str(dst))


def _seed_scenario(db: database.Database, mode: str) -> tuple[str, int, bool]:
    """Seed real SQLite rows and return (kind, ref_id, expected_blocked)."""
    migrated = mode != "premigration_schema_allowed"
    cat = db.add_category("P05 Cat")
    p_leg = db.add_product(cat, "P05 Legacy", 1000, duration_days=30)
    p_comp = db.add_product(cat, "P05 Composite", 2000, duration_days=30)
    sid = db.add_panel_server("P05 Panel", "3xui", "https://panel.example.invalid", "u", "p05-panel-pass")
    ccp_leg = db.create_custom_config_product("P05 Legacy CCP", sid, flat_price_per_gb=100)
    if migrated:
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?", (p_leg,))
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (p_comp,))

    if mode in (
        "bank_reverse_order_composite",
        "bank_reverse_product_composite",
        "bank_reverse_other_owner_allowed",
    ):
        orig_owner = OTHER if mode == "bank_reverse_other_owner_allowed" else BUYER
        orig_pid = p_comp if mode == "bank_reverse_product_composite" else p_leg
        orig_oid = db.create_order(orig_owner, orig_pid, 1000)
        db.add_configs(p_leg, [f"vless://p05-bank-link-{p_leg}"])
        with db._get_conn() as conn:
            cfg_id = conn.execute("SELECT id FROM configs WHERE product_id=? LIMIT 1", (p_leg,)).fetchone()["id"]
            if mode == "bank_reverse_product_composite":
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='legacy', config_id=? WHERE id=?",
                    (cfg_id, orig_oid),
                )
            else:
                conn.execute(
                    "UPDATE orders SET status='approved', service_kind='composite', config_id=? WHERE id=?",
                    (cfg_id, orig_oid),
                )
            # Older bank link: configs.order_id IS NULL, linked only via orders.config_id.
            conn.execute(
                "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=NULL, expires_at='2030-01-01T00:00:00' "
                "WHERE id=?",
                (BUYER, cfg_id),
            )
        ren_oid = db.create_renewal_order(BUYER, "stock", cfg_id, "full", 0, 30, 1200)
        return "order", ren_oid, (mode != "bank_reverse_other_owner_allowed")

    if mode in ("custom_origin_order_composite", "custom_transferred_other_owner_allowed"):
        orig_owner = OTHER if mode == "custom_transferred_other_owner_allowed" else BUYER
        orig_oid = db.create_custom_config_order(
            orig_owner, 10, "p05_custom_orig", sid, 1000, custom_product_id=ccp_leg, custom_duration_days=30
        )
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE orders SET status='approved', service_kind='composite' WHERE id=?",
                (orig_oid,),
            )
        cc_id = db.add_custom_config(
            orig_owner,
            sid,
            "p05_custom_orig",
            10,
            30,
            "https://sub.example.invalid/p05",
            product_id=ccp_leg,
            order_id=orig_oid,
        )
        if mode == "custom_transferred_other_owner_allowed":
            assert db.transfer_custom_config(cc_id, OTHER, BUYER) is True
        ren_oid = db.create_renewal_order(BUYER, "custom", cc_id, "full", 10, 30, 1300)
        return "order", ren_oid, (mode == "custom_origin_order_composite")

    if mode == "wallet_topup_id_collision_allowed":
        comp_oid = db.create_order(BUYER, p_comp, 2000)
        topup_id = db.create_topup(BUYER, 900)
        assert topup_id == comp_oid
        return "wallet_topup", topup_id, False

    if mode == "reseller_fixed_secondary_composite":
        items = [{"product_id": p_leg, "quantity": 1}, {"product_id": p_comp, "quantity": 2}]
        req_text = f"{SECRET_REQ_TEXT} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"
        rid = db.create_reseller_request(
            BUYER,
            0,
            req_text,
            supply_model="fixed_product",
            supply_product_id=p_leg,
            supply_qty=1,
            tier_code="gold",
        )
        db.set_reseller_request_status(rid, "awaiting_payment", price_toman=900)
        return "reseller_request", rid, True

    if mode == "reseller_nonfixed_allowed":
        items = [{"product_id": p_leg, "quantity": 1}, {"product_id": p_comp, "quantity": 2}]
        req_text = f"{SECRET_REQ_TEXT} [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"
        rid = db.create_reseller_request(
            BUYER,
            10,
            req_text,
            supply_model="volume_credit",
            supply_product_id=p_comp,
            supply_qty=1,
            tier_code="gold",
        )
        db.set_reseller_request_status(rid, "awaiting_payment", price_toman=900)
        return "reseller_request", rid, False

    if mode == "premigration_schema_allowed":
        oid = db.create_order(BUYER, p_leg, 1000)
        return "order", oid, False

    raise ValueError(mode)


def _configure_gateways(db: database.Database, monkeypatch) -> None:
    monkeypatch.setattr(egp, "API_BASE_URL", "https://shop.example.invalid")
    for gw in ("zarinpal", "tgstars"):
        db.set_setting(egp.registry.enable_setting(gw), "1")
        for field in egp.registry.GATEWAYS[gw]["fields"]:
            if field["required"]:
                db.set_setting(field["setting"], "25" if field["numeric"] else SECRET_MERCHANT)
    db.set_setting("zarinpal_merchant_id", SECRET_MERCHANT)
    db.set_setting("tgstars_rate_toman_per_star", "25")
    assert egp.is_available(db, "zarinpal") and egp.is_available(db, "tgstars")


# ---------------------------------------------------------------------------
# 1. create_invoice_for — 18 cases
# ---------------------------------------------------------------------------

CREATE_MODES = (
    "bank_reverse_order_composite",
    "bank_reverse_product_composite",
    "custom_origin_order_composite",
    "reseller_fixed_secondary_composite",
    "bank_reverse_other_owner_allowed",
    "custom_transferred_other_owner_allowed",
    "wallet_topup_id_collision_allowed",
    "reseller_nonfixed_allowed",
    "premigration_schema_allowed",
)


@pytest.mark.parametrize("gateway", ("zarinpal", "tgstars"))
@pytest.mark.parametrize("mode", CREATE_MODES)
def test_p05_create_invoice_for_origin_and_controls(
    p05_templates, tmp_path, monkeypatch, caplog, gateway, mode
):
    db = _open_db(p05_templates, tmp_path, migrated=(mode != "premigration_schema_allowed"))
    try:
        kind, ref_id, blocked = _seed_scenario(db, mode)
        _configure_gateways(db, monkeypatch)
        if blocked:
            # Seed a pending invoice to prove refusal happens BEFORE pending-invoice reuse lookup.
            db.create_extra_invoice(gateway, kind, ref_id, BUYER, 900, 36, remote_id=SECRET_REMOTE, payment_url=SECRET_PAY_URL)

        events = []
        orig_pending = db.get_pending_extra_invoice_for_ref

        def obs_pending(*a):
            events.append(("pending_lookup", a))
            return orig_pending(*a)

        monkeypatch.setattr(db, "get_pending_extra_invoice_for_ref", obs_pending)

        async def fake_zarinpal(*a):
            events.append(("zarinpal_create", a))
            return {"remote_id": SECRET_REMOTE, "payment_url": SECRET_PAY_URL, "meta": {"ok": True}}

        monkeypatch.setattr(egp.clients, "zarinpal_create", fake_zarinpal)
        monkeypatch.setattr(egp.secrets, "token_hex", lambda n: "deadbeef")

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()

        if blocked:
            with pytest.raises(egp.ExtraGatewayError, match=r"^composite_unsupported$"):
                asyncio.run(
                    egp.create_invoice_for(
                        db, "p05-tenant", BUYER, gateway, kind, ref_id, 900, SECRET_ORDER_NAME
                    )
                )
            assert events == [], "create_invoice_for must refuse before pending lookup and gateway I/O"
            assert dump(db) == before
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_MERCHANT, SECRET_PAY_URL, SECRET_REMOTE, SECRET_ORDER_NAME, SECRET_REQ_TEXT):
                assert secret not in caplog.text
        else:
            res = asyncio.run(
                egp.create_invoice_for(
                    db, "p05-tenant", BUYER, gateway, kind, ref_id, 900, SECRET_ORDER_NAME
                )
            )
            assert res["gateway"] == gateway and res["invoice_id"] > 0
            assert events[0][0] == "pending_lookup"
            if gateway == "zarinpal":
                assert len(events) == 2 and events[1][0] == "zarinpal_create"
                assert res["payment_url"] == SECRET_PAY_URL
            else:
                assert len(events) == 1 and res["payable_amount"] == 36
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. ref_still_payable — 9 cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mode", CREATE_MODES)
def test_p05_ref_still_payable_origin_and_controls(p05_templates, tmp_path, caplog, mode):
    db = _open_db(p05_templates, tmp_path, migrated=(mode != "premigration_schema_allowed"))
    try:
        kind, ref_id, blocked = _seed_scenario(db, mode)
        iid = db.create_extra_invoice("tgstars", kind, ref_id, BUYER, 900, 36)
        inv = db.get_extra_invoice(iid)
        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()

        res = asyncio.run(egp.ref_still_payable(db, inv))
        assert res is (not blocked)
        assert dump(db) == before
        if blocked:
            assert "composite_unsupported" in caplog.text
            assert SECRET_REQ_TEXT not in caplog.text
        else:
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. check_invoice & process_invoice — 20 cases
# ---------------------------------------------------------------------------

CHECK_MODES = (
    "bank_reverse_order_composite",
    "bank_reverse_product_composite",
    "custom_origin_order_composite",
    "bank_reverse_other_owner_allowed",
    "custom_transferred_other_owner_allowed",
)


@pytest.mark.parametrize("entry", ("check_invoice", "process_invoice"))
@pytest.mark.parametrize("status", ("pending", "completed"))
@pytest.mark.parametrize("mode", CHECK_MODES)
def test_p05_check_and_process_origin_and_controls(
    p05_templates, tmp_path, monkeypatch, caplog, entry, status, mode
):
    db = _open_db(p05_templates, tmp_path, migrated=True)
    try:
        kind, ref_id, blocked = _seed_scenario(db, mode)
        _configure_gateways(db, monkeypatch)
        iid = db.create_extra_invoice(
            "zarinpal", kind, ref_id, BUYER, 900, 900, remote_id=SECRET_REMOTE, payment_url=SECRET_PAY_URL
        )
        db.update_extra_invoice_status(iid, status)
        inv = db.get_extra_invoice(iid)
        events = []

        async def fake_verify(*a):
            events.append(("zarinpal_verify", a))
            return egp.clients.PAID

        monkeypatch.setattr(egp.clients, "zarinpal_verify", fake_verify)

        if entry == "process_invoice":
            async def permissive_check(d, row):
                events.append(("check_invoice", row["id"]))
                return "verified_now" if row["status"] == "pending" else "already_delivered"

            async def permissive_deliver(d, b, row, notify=None):
                events.append(("deliver", row["id"]))
                return "p05-delivered"

            monkeypatch.setattr(egp, "check_invoice", permissive_check)
            monkeypatch.setattr(egp, "deliver", permissive_deliver)

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()
        bot = SimpleNamespace()

        if entry == "check_invoice":
            res = asyncio.run(egp.check_invoice(db, inv))
        else:
            res = asyncio.run(egp.process_invoice(db, bot, inv))

        if blocked:
            if entry == "check_invoice":
                assert res == "error:composite_unsupported"
            else:
                assert res == ("error:composite_unsupported", "")
            assert events == [] and dump(db) == before
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_MERCHANT, SECRET_REMOTE, SECRET_PAY_URL):
                assert secret not in caplog.text
        else:
            assert "composite" not in caplog.text.lower()
            if entry == "check_invoice":
                if status == "completed":
                    assert res == "already_delivered" and events == [] and dump(db) == before
                else:
                    assert res == "verified_now"
                    assert len(events) == 1 and events[0][0] == "zarinpal_verify"
                    assert db.get_extra_invoice(iid)["status"] == "completed"
            else:
                if status == "completed":
                    assert res == ("already_delivered", "")
                    assert events == [("check_invoice", iid)]
                else:
                    assert res == ("verified_now", "p05-delivered")
                    assert events == [("check_invoice", iid), ("deliver", iid)]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. deliver & _finalize_reseller — 8 cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mode",
    (
        "bank_reverse_order_composite",
        "custom_origin_order_composite",
        "bank_reverse_other_owner_allowed",
        "custom_transferred_other_owner_allowed",
    ),
)
def test_p05_deliver_order_origin_and_rejected_before_admin_alert(
    p05_templates, tmp_path, monkeypatch, caplog, mode
):
    db = _open_db(p05_templates, tmp_path, migrated=True)
    try:
        kind, ref_id, blocked = _seed_scenario(db, mode)
        # Rejected order proves composite deliver refuses BEFORE _notify_admins too!
        if blocked:
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET status='rejected' WHERE id=?", (ref_id,))
        iid = db.create_extra_invoice("zarinpal", kind, ref_id, BUYER, 900, 900, remote_id=SECRET_REMOTE)
        inv = db.get_extra_invoice(iid)
        events = []

        async def fake_finalize(d, b, oid, notify_admins_fn=None):
            events.append(("finalize_paid_order", oid))
            return "p05-order-ok"

        async def fake_notify(d, b, text):
            events.append(("notify_admins", text))

        monkeypatch.setattr(egp.abangateway_payment, "finalize_paid_order", fake_finalize)
        monkeypatch.setattr(egp, "_notify_admins", fake_notify)

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()
        res = asyncio.run(egp.deliver(db, SimpleNamespace(), inv))

        if blocked:
            assert res == "composite_unsupported"
            assert events == [] and dump(db) == before
            assert "composite_unsupported" in caplog.text
            assert SECRET_REMOTE not in caplog.text
        else:
            assert res == "p05-order-ok"
            assert events == [("finalize_paid_order", ref_id)]
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


@pytest.mark.parametrize("entry", ("deliver", "_finalize_reseller"))
@pytest.mark.parametrize("mode", ("reseller_fixed_secondary_composite", "reseller_nonfixed_allowed"))
def test_p05_reseller_deliver_and_finalize_helper(
    p05_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    db = _open_db(p05_templates, tmp_path, migrated=True)
    try:
        kind, rid, blocked = _seed_scenario(db, mode)
        iid = db.create_extra_invoice("zarinpal", kind, rid, BUYER, 900, 900)
        inv = db.get_extra_invoice(iid)
        events = []

        orig_complete = db.complete_reseller_request_gateway_payment

        def obs_complete(req_id):
            events.append(("complete_reseller", req_id))
            return orig_complete(req_id)

        monkeypatch.setattr(db, "complete_reseller_request_gateway_payment", obs_complete)

        class Bot:
            async def send_message(self, uid, text, **kw):
                events.append(("send_message", uid))

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()
        fn = egp.deliver if entry == "deliver" else egp._finalize_reseller
        res = asyncio.run(fn(db, Bot(), inv))

        if blocked:
            assert res == "composite_unsupported"
            assert events == [] and dump(db) == before
            assert "composite_unsupported" in caplog.text
            assert SECRET_REQ_TEXT not in caplog.text
        else:
            assert res == ""
            assert [e[0] for e in events] == ["complete_reseller", "send_message"]
            assert db.get_reseller_request(rid)["status"] == "awaiting_bot_info"
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 5. process_stars_payment — 7 cases (Finding 1/2/5 + authority + amount)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    (
        "bank_reverse_order_composite",
        "bank_reverse_product_composite",
        "custom_origin_order_composite",
        "bank_reverse_other_owner_allowed",
        "custom_transferred_other_owner_allowed",
        "foreign_user_composite_opaque",
        "amount_mismatch_composite",
    ),
)
def test_p05_process_stars_payment_origin_and_authority(
    p05_templates, tmp_path, monkeypatch, caplog, case
):
    db = _open_db(p05_templates, tmp_path, migrated=True)
    try:
        seed_mode = (
            "bank_reverse_order_composite"
            if case in ("foreign_user_composite_opaque", "amount_mismatch_composite")
            else case
        )
        kind, ref_id, blocked = _seed_scenario(db, seed_mode)
        iid = db.create_extra_invoice("tgstars", kind, ref_id, BUYER, 900, 36, meta={"retained": "p05"})
        events = []

        for method in ("merge_extra_invoice_meta", "claim_extra_invoice"):
            orig = getattr(db, method)

            def obs(*a, _m=method, _o=orig, **kw):
                events.append((_m, a))
                return _o(*a, **kw)

            monkeypatch.setattr(db, method, obs)

        async def fake_deliver(d, b, row, notify=None):
            events.append(("deliver", row["id"]))
            return "p05-stars-ok"

        async def fake_notify(d, b, text):
            events.append(("notify_admins", text))

        monkeypatch.setattr(egp, "deliver", fake_deliver)
        monkeypatch.setattr(egp, "_notify_admins", fake_notify)

        payer = OTHER if case == "foreign_user_composite_opaque" else BUYER
        amount = 999 if case == "amount_mismatch_composite" else 36
        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()

        res = asyncio.run(egp.process_stars_payment(db, SimpleNamespace(), iid, payer, amount, "XTR", SECRET_CHARGE))

        if case == "foreign_user_composite_opaque":
            # Opaque refusal for foreign user: no composite disclosure, no metadata/claim/delivery.
            assert "composite" not in res.lower()
            assert res == "⚠️ پرداخت دریافت شد ولی فاکتور یافت نشد. با پشتیبانی تماس بگیرید."
            assert [e[0] for e in events] == ["notify_admins"]
            assert dump(db) == before
            assert "composite" not in caplog.text.lower()
        elif blocked:
            assert res == "composite_unsupported"
            assert events == [] and dump(db) == before
            assert "composite_unsupported" in caplog.text
            assert SECRET_CHARGE not in res + caplog.text
        else:
            assert res == "p05-stars-ok"
            assert [e[0] for e in events] == ["merge_extra_invoice_meta", "claim_extra_invoice", "deliver"]
            assert json.loads(db.get_extra_invoice(iid)["meta"]) == {"retained": "p05", "charge_id": SECRET_CHARGE}
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 6. poll_loop — 2 cases (Finding 1/2/5 + last_checked isolation + throttle)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("send_failure", (False, True))
def test_p05_poll_loop_origin_throttle_and_cache_isolation(
    p05_templates, tmp_path, monkeypatch, caplog, send_failure
):
    db = _open_db(p05_templates, tmp_path, migrated=True)
    try:
        # Seed Finding 1/2 composite bank reverse-link order AND Finding 5 allowed other-owner order.
        _, comp_oid, comp_blocked = _seed_scenario(db, "bank_reverse_order_composite")
        assert comp_blocked is True
        _, leg_oid, leg_blocked = _seed_scenario(db, "bank_reverse_other_owner_allowed")
        assert leg_blocked is False

        comp_iid = db.create_extra_invoice("zarinpal", "order", comp_oid, BUYER, 900, 900, remote_id=SECRET_REMOTE)
        leg_iid = db.create_extra_invoice("zarinpal", "order", leg_oid, BUYER, 900, 900, remote_id="leg-remote")
        comp_row = dict(db.get_extra_invoice(comp_iid))
        leg_row = dict(db.get_extra_invoice(leg_iid))

        times = [100.0, 105.0, 112.0]
        idx = [0]
        events = []
        coro = None

        def cache_snap():
            return dict(coro.cr_frame.f_locals["last_checked"])

        monkeypatch.setattr(db, "expire_stale_extra_invoices", lambda: None)
        monkeypatch.setattr(db, "purge_old_extra_invoices", lambda days=7: None)
        # Permissive listing forces poll_loop's own per-invoice guard to run.
        monkeypatch.setattr(db, "list_open_extra_invoices", lambda limit=100: [comp_row, leg_row])

        async def fake_process(d, b, inv):
            events.append(("process", times[idx[0]], inv["id"], cache_snap()))
            return "verified_now", f"ok:{inv['id']}"

        class Bot:
            async def send_message(self, uid, text):
                events.append(("send", times[idx[0]], uid, text, cache_snap()))
                if send_failure and "composite" in text.lower():
                    raise RuntimeError("synthetic send blocked")

        async def fake_sleep(interval):
            events.append(("sleep", times[idx[0]], cache_snap()))
            idx[0] += 1
            if idx[0] >= len(times):
                raise asyncio.CancelledError

        monkeypatch.setattr(egp, "process_invoice", fake_process)
        monkeypatch.setattr(egp.asyncio, "get_running_loop", lambda: SimpleNamespace(time=lambda: times[idx[0]]))
        monkeypatch.setattr(egp.asyncio, "sleep", fake_sleep)

        caplog.set_level(logging.WARNING)
        caplog.clear()
        coro = egp.poll_loop(Bot(), db, 15)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(coro)

        # Composite invoice NEVER processed and NEVER inserted into last_checked.
        assert [e[:3] for e in events if e[0] == "process"] == [
            ("process", 100.0, leg_iid),
            ("process", 112.0, leg_iid),
        ]
        for e in events:
            assert comp_iid not in e[-1], f"composite invoice leaked into last_checked: {e}"
        # Refusal sent at t=100 and t=112, throttled at t=105 (5s < 12s), even when send raises.
        refusal_sends = [e for e in events if e[0] == "send" and "composite" in e[3].lower()]
        assert [(e[1], e[2], e[3]) for e in refusal_sends] == [
            (100.0, BUYER, "composite_unsupported"),
            (112.0, BUYER, "composite_unsupported"),
        ]
        ok_sends = [e for e in events if e[0] == "send" and e[3] == f"ok:{leg_iid}"]
        assert [(e[1], e[2]) for e in ok_sends] == [(100.0, BUYER), (112.0, BUYER)]
        assert "composite_unsupported" in caplog.text
        assert SECRET_REMOTE not in caplog.text
    finally:
        db.close()
