"""Owner tests for supported Telegram list filtering and fixed request-text admission."""
import asyncio
import json

import pytest

from tests._harness.legacy_bot import FakeMessage, FakeUser, FakeCallbackQuery, RecordingBot, TelegramLog, find_handler, make_state
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_t052_identification_and_delivery_origin import BUYER, _open_db, _seed_catalog, _seed_origin_renewal, _mark
from tests.integration.test_composite_telegram_payment_policies import closure
from tests.characterization.test_buy_start import shop
import handlers_user


@pytest.mark.parametrize("entry", ["product", "qty", "finalize"])
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
def test_fixed_fsm_secondary_item_refused_before_mutation(shop, monkeypatch, entry, representation):
    from tests.integration.test_composite_reseller_request_callers import products, helper, BUYER as user
    db, pid, other, _ = products(shop, monkeypatch, "legacy", representation)
    text = "Note [[RESSELLER_SUPPLY_ITEMS:" + json.dumps([
        {"product_id": pid, "quantity": 2}, {"product_id": other, "quantity": 1},
    ], separators=(",", ":")) + "]]"
    async def scenario():
        log = TelegramLog()
        state = make_state(user)
        initial = dict(resreq_supply_model="fixed_product", resreq_supply_product_id=pid,
                       resreq_supply_product_name="Legacy", resreq_supply_qty=2,
                       resreq_volume=0, resreq_text=text, resreq_bot_choice="none")
        await state.update_data(**initial)
        await state.set_state("preserved")
        msg = FakeMessage(log, user, from_user=FakeUser(user), text="3")
        msg.bot = RecordingBot(log)
        call = FakeCallbackQuery(log, msg.from_user, f"resreq_supplyprod:{pid}", msg)
        fn = helper(shop, "_resreq_finalize") if entry == "finalize" else find_handler(
            shop.router, "callback_query" if entry == "product" else "message",
            "reseller_request_supply_product" if entry == "product" else "reseller_request_supply_qty")
        before = dump(db)
        for _ in range(2):
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                await fn(call if entry == "product" else msg, state)
            assert await state.get_data() == initial and await state.get_state() == "preserved"
            assert dump(db) == before and log.events == []
    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["order", "catalog", "custom_order", "custom_origin", "config_forward", "config_reverse"])
def test_supported_my_orders_list_omits_composite_and_keeps_legacy(tmp_path, mode, caplog):
    db = _open_db(tmp_path, migrated=True, add_ccp_kind=True)
    try:
        ids = _seed_catalog(db)
        ordinary = db.create_order(BUYER, ids.prod_leg, 1000)
        if mode == "order":
            blocked = db.create_order(BUYER, ids.prod_leg, 1000)
            _mark(db, "orders", blocked)
            forbidden = f"o{blocked}"
        elif mode == "catalog":
            blocked = db.create_order(BUYER, ids.prod_orig_comp, 1000)
            _mark(db, "products", ids.prod_orig_comp)
            forbidden = f"o{blocked}"
        elif mode == "custom_order":
            blocked = db.create_custom_config_order(BUYER, 10, "synthetic", ids.sid, 1000, custom_product_id=ids.ccp_leg)
            _mark(db, "custom_config_products", ids.ccp_leg)
            forbidden = f"o{blocked}"
        else:
            kind = "custom" if mode == "custom_origin" else "config"
            _, target, _ = _seed_origin_renewal(db, ids, target_kind=kind,
                link_mode="reverse" if mode.endswith("reverse") else "forward",
                marker_on="origin_order", origin_owner=BUYER)
            forbidden = ("x" if kind == "custom" else "c") + str(target)
            if kind == "config":
                # The originating approval's normal list association is explicit.
                with db._get_conn() as conn:
                    conn.execute("UPDATE orders SET config_id=? WHERE id=(SELECT order_id FROM configs WHERE id=?)",
                                 (target, target))
        router = handlers_user.create_user_router(db, is_main_bot=True)
        before = dump(db)
        log = TelegramLog()
        msg = FakeMessage(log, BUYER, from_user=FakeUser(BUYER))
        call = FakeCallbackQuery(log, msg.from_user, "mo_back", msg)
        asyncio.run(find_handler(router, "callback_query", "cb_my_orders_back")(call))
        buttons = [b.callback_data for event in log.events if event.reply_markup and hasattr(event.reply_markup, "inline_keyboard")
                   for row in event.reply_markup.inline_keyboard for b in row]
        assert f"mo_v:{forbidden}" not in buttons, "composite service/order entered supported legacy list"
        assert f"mo_v:o{ordinary}" in buttons
        assert dump(db) == before and "composite" in caplog.text
        assert "SECRET-" not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("entry", ["volume", "miniapp"])
@pytest.mark.parametrize("catalog", ["composite", "legacy", "empty"])
def test_registered_fixed_continuation_checks_before_first_fsm_mutation(tmp_path, entry, catalog):
    from tests.integration.test_composite_reseller_fixed_tier_fsm import (
        _open_main_db, _mark_product_composite, _CallbackWithMarkup, BUYER as user,
    )
    db = _open_main_db(tmp_path, migrated=True)
    try:
        assert db.get_reseller_tier("gold")["model"] == "fixed_product"
        db.update_reseller_tier("gold", min_volume_gb=0)
        pid = None
        if catalog != "empty":
            pid = db.add_product(db.add_category("Synthetic"), "Synthetic", 1000,
                                 is_auto_provision=True, auto_provision_volume_gb=10)
            if catalog == "composite":
                _mark_product_composite(db, pid)
        router = handlers_user.create_user_router(db, is_main_bot=True)
        async def scenario():
            log = TelegramLog()
            bot = RecordingBot(log)
            msg = FakeMessage(log, user, from_user=FakeUser(user), text="100")
            msg.bot = bot
            event = msg if entry == "volume" else _CallbackWithMarkup(log, msg.from_user, "resreq_miniapp:1", msg, bot)
            state = make_state(user)
            initial = dict(keep=7, resreq_volume=100, resreq_text="Synthetic", resreq_bot_choice="none")
            if entry == "volume":
                initial["resreq_tier"] = "gold"
            else:
                initial["resreq_axes"] = {"reseller_axis_supply_volume_enabled": False,
                                         "reseller_axis_supply_fixed_product_enabled": True}
            await state.update_data(**initial)
            await state.set_state("preserved")
            before = dump(db)
            fn = find_handler(router, "message" if entry == "volume" else "callback_query",
                              "reseller_request_volume" if entry == "volume" else "reseller_request_miniapp")
            if catalog == "composite":
                with pytest.raises(ValueError, match="^composite_unsupported$"):
                    await fn(event, state)
                assert await state.get_state() == "preserved" and await state.get_data() == initial
                assert log.events == [] and dump(db) == before
            else:
                await fn(event, state)
                if catalog == "legacy":
                    assert str(await state.get_state()).endswith(":waiting_supply_product")
                    buttons = [b.callback_data for e in log.events if e.reply_markup and hasattr(e.reply_markup, "inline_keyboard")
                               for row in e.reply_markup.inline_keyboard for b in row]
                    assert f"resreq_supplyprod:{pid}" in buttons
                    assert db.list_reseller_requests() == []
                else:
                    assert await state.get_state() is None and await state.get_data() == {}
                    requests = db.list_reseller_requests()
                    assert len(requests) == (0 if entry == "volume" else 1)
                    if requests:
                        assert requests[0]["supply_model"] == "volume_credit" and requests[0]["volume_gb"] == 100
        asyncio.run(scenario())
    finally:
        db.close()
