"""T052-P06 orchestrator-owned regression tests: extra_gateway_user.py & extra_gateway_admin.py.

Covers Finding 1 & 2 (originating-purchase composite identification, including
bank configs with configs.order_id IS NULL pointing back through same-owner
orders.config_id, and custom configs with composite originating purchases),
Finding 5 (cross-owner former-owner origin allowed controls, including after
transfer_custom_config), compact multi-item fixed reseller requests, non-fixed
reseller requests, wallet collisions, pre-migration schemas without service_kind,
authority/opaque unauthorized refusal, and secret non-disclosure across:
  - extra_gateway_user.py: make_order_handler, _order_label, stars_pre_checkout,
    stars_successful_payment, cb_check_extra_gateway
  - extra_gateway_admin.py: _load_invoices, _show_invoices (cb_xgw_payments,
    including beyond page 50 and other gateways), cb_view_xgw_invoice,
    cb_check_xgw_invoice, cb_cancel_xgw_invoice
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
from pathlib import Path
import shutil
from types import SimpleNamespace

from aiogram import Router
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

from composite import migrations
import database
import extra_gateway_admin as admin
import extra_gateway_payment as egp
import extra_gateway_user as user
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER = 9001
BUYER = 7301
OTHER = 7302

SECRET_REMOTE = "p06-secret-remote-id"
SECRET_PAY_URL = "https://pay.example.invalid/p06-secret"
SECRET_CHARGE = "p06-secret-stars-charge"
SECRET_REQ_TEXT = "p06-secret-reseller-note"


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
            expected_release="001-composite-subscriptions-t052-p06",
        )
        db = database.Database(str(db_path))
    db.add_or_update_user(BUYER, "buyer7301", "Buyer")
    db.add_or_update_user(OTHER, "other7302", "Other")
    with db._get_conn() as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    return db_path


@pytest.fixture(scope="module")
def p06_templates(tmp_path_factory):
    root = tmp_path_factory.mktemp("p06_templates")
    return {
        "migrated": _build_template(root / "migrated", migrated=True),
        "premigration": _build_template(root / "premigration", migrated=False),
    }


def _open_db(p06_templates, tmp_path: Path, *, migrated: bool) -> database.Database:
    src = p06_templates["migrated" if migrated else "premigration"]
    dst = tmp_path / ("migrated.db" if migrated else "premigration.db")
    shutil.copyfile(src, dst)
    return database.Database(str(dst))


def _seed_scenario(db: database.Database, mode: str) -> tuple[str, int, bool]:
    """Seed real SQLite rows and return (kind, ref_id, expected_blocked)."""
    migrated = mode != "premigration_schema_allowed"
    cat = db.add_category("P06 Cat")
    p_leg = db.add_product(cat, "P06 Legacy", 1000, duration_days=30)
    p_comp = db.add_product(cat, "P06 Composite", 2000, duration_days=30)
    sid = db.add_panel_server("P06 Panel", "3xui", "https://panel.example.invalid", "u", "p06-panel-pass")
    ccp_leg = db.create_custom_config_product("P06 Legacy CCP", sid, flat_price_per_gb=100)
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
        db.add_configs(p_leg, [f"vless://p06-bank-link-{p_leg}"])
        with db._get_conn() as conn:
            cfg_id = conn.execute("SELECT id FROM configs WHERE product_id=? LIMIT 1", (p_leg,)).fetchone()["id"]
            order_kind = "legacy" if mode == "bank_reverse_product_composite" else "composite"
            conn.execute(
                "UPDATE orders SET status='approved', service_kind=?, config_id=? WHERE id=?",
                (order_kind, cfg_id, orig_oid),
            )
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
            orig_owner, 10, f"p06_custom_{p_leg}", sid, 1000, custom_product_id=ccp_leg, custom_duration_days=30
        )
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved', service_kind='composite' WHERE id=?", (orig_oid,))
        cc_id = db.add_custom_config(
            orig_owner,
            sid,
            f"p06_custom_{p_leg}",
            10,
            30,
            "https://sub.example.invalid/p06",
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


# ---------------------------------------------------------------------------
# 1. extra_gateway_user.py: make_order_handler & _order_label — 12 cases
# ---------------------------------------------------------------------------

ORDER_ENTRY_MODES = (
    "bank_reverse_order_composite",
    "bank_reverse_product_composite",
    "custom_origin_order_composite",
    "bank_reverse_other_owner_allowed",
    "custom_transferred_other_owner_allowed",
    "premigration_schema_allowed",
)


@pytest.mark.parametrize("entry", ("handler", "label"))
@pytest.mark.parametrize("mode", ORDER_ENTRY_MODES)
def test_p06_user_order_entry_and_label_origin_controls(
    p06_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    db = _open_db(p06_templates, tmp_path, migrated=(mode != "premigration_schema_allowed"))
    try:
        kind, oid, blocked = _seed_scenario(db, mode)
        assert kind == "order"
        db.set_setting("miniapp_tenant_id", "p06-tenant")
        effects = []
        answers = []
        messages = []

        async def policy(order, key):
            effects.append(("policy", order["id"], key))
            return None

        async def notify(*a):
            effects.append(("notify", a))

        monkeypatch.setattr(user.egp, "is_available", lambda *a: True)

        async def permissive_create(*a):
            effects.append(("create_invoice_for", a[3], a[4], a[5]))
            return {
                "invoice_id": 777,
                "payable_amount": 900,
                "payment_url": SECRET_PAY_URL,
                "meta": {},
                "gateway": "zarinpal",
            }

        async def permissive_present(*a):
            effects.append(("present_invoice", a[2], a[4]))

        monkeypatch.setattr(user.egp, "create_invoice_for", permissive_create)
        monkeypatch.setattr(user, "present_invoice", permissive_present)

        router = Router()
        user.register(router, db, True, policy, None, notify)
        handler = router.callback_query.handlers[0].callback  # pay_zarinpal
        closure = dict(zip(handler.__code__.co_freevars, handler.__closure__))
        label_fn = closure["_order_label"].cell_contents
        order = db.get_order(oid)

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()

        if entry == "label":
            if blocked:
                with pytest.raises(egp.ExtraGatewayError, match=r"^composite_unsupported$"):
                    asyncio.run(label_fn(order, oid))
                assert "composite_unsupported" in caplog.text
                assert effects == [] and dump(db) == before
            else:
                res = asyncio.run(label_fn(order, oid))
                assert f"#{oid}" in res
                assert "composite" not in caplog.text.lower()
                assert dump(db) == before
            return

        # Replace _order_label with a permissive spy so handler admission is tested independently.
        async def permissive_label(o, i):
            effects.append(("label", i))
            return f"order-{i}"

        closure["_order_label"].cell_contents = permissive_label

        async def ans(text=None, **kw):
            answers.append((text, kw))

        async def msg_ans(text=None, **kw):
            messages.append((text, kw))

        call = SimpleNamespace(
            from_user=SimpleNamespace(id=BUYER),
            data="pay_zarinpal",
            answer=ans,
            message=SimpleNamespace(answer=msg_ans),
        )

        async def get_data():
            return {"order_id": oid}

        state = SimpleNamespace(get_data=get_data)
        asyncio.run(handler(call, state, SimpleNamespace()))

        if blocked:
            assert answers == [("composite_unsupported", {"show_alert": True})]
            assert effects == [] and messages == [] and dump(db) == before
            assert "composite_unsupported" in caplog.text
            assert SECRET_PAY_URL not in caplog.text
        else:
            assert answers == [("در حال ساخت فاکتور...", {})]
            assert [e[0] for e in effects] == ["policy", "label", "create_invoice_for", "present_invoice"]
            assert messages == [] and dump(db) == before
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. extra_gateway_user.py: register_early adapters — 30 cases
# ---------------------------------------------------------------------------

ADAPTER_MODES = (
    "bank_reverse_order_composite",
    "bank_reverse_product_composite",
    "custom_origin_order_composite",
    "reseller_fixed_secondary_composite",
    "bank_reverse_other_owner_allowed",
    "custom_transferred_other_owner_allowed",
    "wallet_topup_id_collision_allowed",
    "reseller_nonfixed_allowed",
    "premigration_schema_allowed",
    "foreign_user_composite_opaque",
)


@pytest.mark.parametrize("entry", ("pre", "success", "check"))
@pytest.mark.parametrize("mode", ADAPTER_MODES)
def test_p06_user_early_adapters_origin_and_authority(
    p06_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    migrated = mode != "premigration_schema_allowed"
    db = _open_db(p06_templates, tmp_path, migrated=migrated)
    try:
        seed_mode = "bank_reverse_order_composite" if mode == "foreign_user_composite_opaque" else mode
        kind, ref_id, blocked = _seed_scenario(db, seed_mode)
        gw = "zarinpal" if entry == "check" else "tgstars"
        iid = db.create_extra_invoice(
            gw, kind, ref_id, BUYER, 900, 36, remote_id=SECRET_REMOTE, payment_url=SECRET_PAY_URL
        )
        db.update_extra_invoice_status(iid, "pending")
        actor_id = OTHER if mode == "foreign_user_composite_opaque" else BUYER

        effects = []
        answers = []
        messages = []

        async def permissive_payable(d, row):
            effects.append(("ref_still_payable", row["id"]))
            return True

        async def permissive_stars(d, b, inv_id, uid, amt, cur, chg, notify=None):
            effects.append(("process_stars_payment", inv_id, uid))
            if mode == "foreign_user_composite_opaque":
                return await orig_stars(d, b, inv_id, uid, amt, cur, chg, notify)
            return "p06-stars-delivered"

        async def permissive_process(d, b, row, notify=None):
            effects.append(("process_invoice", row["id"]))
            return "verified_now", "p06-check-delivered"

        orig_stars = egp.process_stars_payment
        monkeypatch.setattr(user.egp, "ref_still_payable", permissive_payable)
        monkeypatch.setattr(user.egp, "process_stars_payment", permissive_stars)
        monkeypatch.setattr(user.egp, "process_invoice", permissive_process)

        class Bot:
            async def send_message(self, uid, text, **kw):
                effects.append(("bot_send", uid))

        router = Router()
        user.register_early(router, db, True)

        async def ans(*a, **kw):
            answers.append((a, kw))

        async def msg_ans(*a, **kw):
            messages.append((a, kw))

        actor = SimpleNamespace(id=actor_id)
        payment = SimpleNamespace(
            invoice_payload=f"xg:{iid}",
            total_amount=36,
            currency="XTR",
            telegram_payment_charge_id=SECRET_CHARGE,
        )
        obj = SimpleNamespace(
            invoice_payload=f"xg:{iid}",
            total_amount=36,
            currency="XTR",
            from_user=actor,
            answer=ans,
            successful_payment=payment,
            data=f"xgw_check:{iid}",
            message=SimpleNamespace(answer=msg_ans),
        )
        obs_name, fn_name = {
            "pre": ("pre_checkout_query", "stars_pre_checkout"),
            "success": ("message", "stars_successful_payment"),
            "check": ("callback_query", "cb_check_extra_gateway"),
        }[entry]
        fn = [h.callback for h in getattr(router, obs_name).handlers if h.callback.__name__ == fn_name][0]

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()
        asyncio.run(fn(obj) if entry == "pre" else fn(obj, Bot()))

        assert dump(db) == before
        if mode == "foreign_user_composite_opaque":
            if entry == "pre":
                assert answers == [((), {"ok": False, "error_message": "این فاکتور دیگر معتبر نیست. لطفاً دوباره از منو اقدام کن."})]
                assert effects == []
            elif entry == "check":
                assert answers == [(("فاکتور یافت نشد.",), {"show_alert": True})]
                assert effects == [] and messages == []
            else:
                # Foreign user passes through to process_stars_payment which returns opaque legacy message.
                assert answers == [(("⚠️ پرداخت دریافت شد ولی فاکتور یافت نشد. با پشتیبانی تماس بگیرید.",), {})]
            assert "composite" not in (str(answers) + str(messages) + caplog.text).lower()
            return

        if blocked:
            assert effects == [] and messages == []
            if entry == "pre":
                assert answers == [((), {"ok": False, "error_message": "composite_unsupported"})]
            elif entry == "success":
                assert answers == [(("composite_unsupported",), {})]
            else:
                assert answers == [(("composite_unsupported",), {"show_alert": True})]
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_REMOTE, SECRET_PAY_URL, SECRET_CHARGE, SECRET_REQ_TEXT):
                assert secret not in str(answers) + caplog.text
        else:
            assert "composite" not in caplog.text.lower()
            if entry == "pre":
                assert answers == [((), {"ok": True})]
                assert effects == [("ref_still_payable", iid)]
            elif entry == "success":
                assert answers == [(("p06-stars-delivered",), {})]
                assert effects == [("process_stars_payment", iid, BUYER)]
            else:
                assert answers == [(("در حال بررسی وضعیت پرداخت...",), {})]
                assert messages == [(("p06-check-delivered",), {})]
                assert effects == [("process_invoice", iid)]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 3. extra_gateway_admin.py: view, check, cancel callbacks — 30 cases
# ---------------------------------------------------------------------------

ADMIN_DECISION_MODES = (
    "bank_reverse_order_composite",
    "bank_reverse_product_composite",
    "custom_origin_order_composite",
    "reseller_fixed_secondary_composite",
    "bank_reverse_other_owner_allowed",
    "custom_transferred_other_owner_allowed",
    "wallet_topup_id_collision_allowed",
    "reseller_nonfixed_allowed",
    "premigration_schema_allowed",
    "non_admin_composite_opaque",
)


@pytest.mark.parametrize("entry", ("view", "check", "cancel"))
@pytest.mark.parametrize("mode", ADMIN_DECISION_MODES)
def test_p06_admin_view_check_cancel_origin_and_authority(
    p06_templates, tmp_path, monkeypatch, caplog, entry, mode
):
    migrated = mode != "premigration_schema_allowed"
    db = _open_db(p06_templates, tmp_path, migrated=migrated)
    try:
        seed_mode = "bank_reverse_order_composite" if mode == "non_admin_composite_opaque" else mode
        kind, ref_id, blocked = _seed_scenario(db, seed_mode)
        iid = db.create_extra_invoice(
            "zarinpal", kind, ref_id, BUYER, 900, 900, remote_id=SECRET_REMOTE, payment_url=SECRET_PAY_URL
        )
        db.update_extra_invoice_status(iid, "pending")
        actor_id = BUYER if mode == "non_admin_composite_opaque" else OWNER
        events = []

        orig_cancel = db.cancel_and_delete_extra_invoice

        def obs_cancel(inv_id):
            events.append(("cancel_delete", inv_id))
            if blocked:
                # Permissive DB delete so callback-local refusal is tested independently of DB guard.
                with db._get_conn() as conn:
                    conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (inv_id,))
            else:
                orig_cancel(inv_id)

        monkeypatch.setattr(db, "cancel_and_delete_extra_invoice", obs_cancel)

        async def permissive_process(d, b, inv):
            events.append(("process_invoice", inv["id"]))
            return "verified_now", "p06-admin-delivered"

        monkeypatch.setattr(egp, "process_invoice", permissive_process)

        async def replace_view(call, text, **kw):
            events.append(("render", text))

        async def unused(*a, **kw):
            raise AssertionError("unexpected settings UI")

        def cb_id(data, prefix):
            return int(data.split(":", 1)[1])

        router = Router()
        admin.register(
            router, db, True, lambda uid: uid == OWNER, lambda uid: uid == OWNER, unused, replace_view, unused, cb_id
        )

        async def ans(text=None, **kw):
            events.append(("answer", text, kw))

        async def msg_ans(text=None, **kw):
            events.append(("message", text))

        call = SimpleNamespace(
            from_user=SimpleNamespace(id=actor_id),
            data=f"{entry}_xgw_invoice:{iid}",
            answer=ans,
            message=SimpleNamespace(answer=msg_ans),
        )
        fn = [h.callback for h in router.callback_query.handlers if h.callback.__name__ == f"cb_{entry}_xgw_invoice"][0]

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()
        asyncio.run(fn(call, SimpleNamespace()) if entry == "check" else fn(call))

        if mode == "non_admin_composite_opaque":
            assert events == [("answer", None, {})]
            assert dump(db) == before
            assert "composite" not in caplog.text.lower()
            return

        if blocked:
            assert events == [("answer", "composite_unsupported", {"show_alert": True})]
            assert dump(db) == before
            assert "composite_unsupported" in caplog.text
            for secret in (SECRET_REMOTE, SECRET_PAY_URL, SECRET_REQ_TEXT):
                assert secret not in str(events) + caplog.text
        else:
            assert "composite" not in caplog.text.lower()
            if entry == "view":
                assert [e[0] for e in events] == ["render", "answer"]
                assert f"#{iid}" in events[0][1]
                assert dump(db) == before
            elif entry == "check":
                assert events == [
                    ("answer", "در حال بررسی...", {}),
                    ("process_invoice", iid),
                    ("message", "p06-admin-delivered"),
                ]
                assert dump(db) == before
            else:
                assert events[0] == ("cancel_delete", iid)
                assert events[1] == ("answer", "✅ فاکتور لغو و حذف شد.", {})
                assert events[2][0] == "render"
                assert db.get_extra_invoice(iid) is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 4. extra_gateway_admin.py: list / beyond-50 / other-gateway / cancel-mixed — 5 cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "scenario",
    (
        "bank_reverse_in_page",
        "bank_reverse_beyond_50",
        "bank_reverse_other_gateway",
        "finding5_former_owner_allowed",
        "cancel_allowed_while_other_composite_exists",
    ),
)
def test_p06_admin_list_origin_beyond_page_and_other_gateway(
    p06_templates, tmp_path, monkeypatch, caplog, scenario
):
    db = _open_db(p06_templates, tmp_path, migrated=True)
    try:
        seed_mode = (
            "bank_reverse_other_owner_allowed"
            if scenario == "finding5_former_owner_allowed"
            else "bank_reverse_order_composite"
        )
        _, oid, is_comp = _seed_scenario(db, seed_mode)
        comp_gw = "tgstars" if scenario == "bank_reverse_other_gateway" else "zarinpal"
        target_iid = db.create_extra_invoice(
            comp_gw, "order", oid, BUYER, 900, 900, remote_id=SECRET_REMOTE, payment_url=SECRET_PAY_URL
        )
        with db._get_conn() as conn:
            conn.execute(
                "UPDATE extra_gateway_invoices SET status='pending', created_at='2000-01-01 00:00:00', "
                "updated_at='2000-01-01T00:00:00' WHERE id=?",
                (target_iid,),
            )

        extra_count = 51 if scenario == "bank_reverse_beyond_50" else 1
        allowed_ids = []
        for idx in range(extra_count):
            tid = db.create_topup(OTHER, 500 + idx)
            aid = db.create_extra_invoice("zarinpal", "wallet_topup", tid, OTHER, 500 + idx, 500 + idx)
            with db._get_conn() as conn:
                conn.execute(
                    "UPDATE extra_gateway_invoices SET status='pending', created_at='2030-01-01 00:00:00', "
                    "updated_at='2030-01-01T00:00:00' WHERE id=?",
                    (aid,),
                )
            allowed_ids.append(aid)

        events = []
        for method in ("expire_stale_extra_invoices", "purge_old_extra_invoices", "list_extra_invoices"):
            orig = getattr(db, method)

            def obs(*a, _m=method, _o=orig, **kw):
                events.append((_m, a))
                return _o(*a, **kw)

            monkeypatch.setattr(db, method, obs)

        async def replace_view(call, text, **kw):
            cbs = [
                b.callback_data
                for row in kw["reply_markup"].inline_keyboard
                for b in row
                if b.callback_data
            ]
            events.append(("render", text, cbs))

        async def unused(*a, **kw):
            raise AssertionError("unexpected settings UI")

        router = Router()
        admin.register(
            router,
            db,
            True,
            lambda uid: uid == OWNER,
            lambda uid: uid == OWNER,
            unused,
            replace_view,
            unused,
            lambda data, pfx: int(data.split(":", 1)[1]),
        )

        async def ans(text=None, **kw):
            events.append(("answer", text, kw))

        before = dump(db)
        caplog.set_level(logging.WARNING)
        caplog.clear()

        if scenario == "cancel_allowed_while_other_composite_exists":
            cancel_id = allowed_ids[0]
            call = SimpleNamespace(
                from_user=SimpleNamespace(id=OWNER),
                data=f"cancel_xgw_invoice:{cancel_id}",
                answer=ans,
                message=SimpleNamespace(),
            )
            fn = [h.callback for h in router.callback_query.handlers if h.callback.__name__ == "cb_cancel_xgw_invoice"][0]
            asyncio.run(fn(call))

            # Allowed row deleted, single success answer (no double-alert), NO expire/purge, composite excluded.
            assert db.get_extra_invoice(cancel_id) is None
            assert db.get_extra_invoice(target_iid)["status"] == "pending"
            assert [e[0] for e in events] == ["answer", "list_extra_invoices", "render"]
            assert events[0] == ("answer", "✅ فاکتور لغو و حذف شد.", {})
            assert f"view_xgw_invoice:{target_iid}" not in events[2][2]
            assert "composite_unsupported" in caplog.text
            return

        call = SimpleNamespace(
            from_user=SimpleNamespace(id=OWNER),
            data="adm_xgw_payments:zarinpal",
            answer=ans,
            message=SimpleNamespace(),
        )
        fn = [h.callback for h in router.callback_query.handlers if h.callback.__name__ == "cb_xgw_payments"][0]
        # Verify _load_invoices closure remains accessible via inspect.getclosurevars.
        show_fn = inspect.getclosurevars(fn).nonlocals["_show_invoices"]
        assert "_load_invoices" in inspect.getclosurevars(show_fn).nonlocals

        asyncio.run(fn(call))

        if is_comp:
            assert dump(db) == before
            assert not any(e[0] in ("expire_stale_extra_invoices", "purge_old_extra_invoices") for e in events)
            assert [e[0] for e in events] == ["answer", "list_extra_invoices", "render", "answer"]
            assert events[0] == ("answer", "composite_unsupported", {"show_alert": True})
            assert events[3] == ("answer", None, {})
            rendered_cbs = events[2][2]
            assert f"view_xgw_invoice:{target_iid}" not in rendered_cbs
            assert f"view_xgw_invoice:{allowed_ids[-1]}" in rendered_cbs
            assert "composite_unsupported" in caplog.text
            assert SECRET_REMOTE not in str(events) + caplog.text
        else:
            assert [e[0] for e in events] == [
                "expire_stale_extra_invoices",
                "purge_old_extra_invoices",
                "list_extra_invoices",
                "render",
                "answer",
            ]
            assert events[-1] == ("answer", None, {})
            assert f"view_xgw_invoice:{target_iid}" in events[3][2]
            assert "composite" not in caplog.text.lower()
    finally:
        db.close()
