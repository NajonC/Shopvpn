"""Orchestrator-owned custom selection/namespace admission before any effects."""
import asyncio

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()

import handlers_user
from states import CustomConfigFlow
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, find_handler, make_state
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_custom_selection_guards import catalog, USER_ID
from tests.integration.test_composite_telegram_payment_policies import closure


@pytest.mark.parametrize('representation', ['dict', 'sqlite'])
@pytest.mark.parametrize('entry', ['select', 'apply', 'start', 'username', 'random'])
def test_custom_admission_before_namespace_or_fsm(catalog, monkeypatch, representation, entry, caplog):
    c = catalog
    c.configure(overrides={c.alpha_id: 'composite'}, representation=representation)
    if entry != 'start':
        c.db.update_custom_config_product(c.beta_id, is_active=0)
    c.db.update_custom_config_product(c.alpha_id, name='SECRET-CUSTOM-PLAN')
    effects = []
    for name in ['get_custom_config_prefix', 'is_custom_username_taken', 'get_panel_server',
                 'get_custom_config_product_tiers', 'calc_custom_config_product_price']:
        original = getattr(c.db, name)
        def record(*args, _name=name, _original=original, **kwargs):
            effects.append(_name)
            return _original(*args, **kwargs)
        monkeypatch.setattr(c.db, name, record)
    original_choices = handlers_user.random.choices
    def choices(*args, **kwargs):
        effects.append('random')
        return original_choices(*args, **kwargs)
    monkeypatch.setattr(handlers_user.random, 'choices', choices)
    before = dump(c.db)

    async def run():
        log = TelegramLog()
        state = make_state(USER_ID)
        await state.set_state(CustomConfigFlow.waiting_username)
        data = {'product_id': c.alpha_id, 'panel_server_id': c.s1, 'sentinel': 'keep'}
        await state.set_data(data)
        msg = FakeMessage(log, USER_ID, from_user=FakeUser(USER_ID), text='new_name')
        username = find_handler(c.router, 'message', 'custom_config_receive_username')
        pick = find_handler(c.router, 'callback_query', 'cb_custom_config_pick_product')
        if entry == 'select':
            await closure(pick, '_custom_config_select_product')(msg, state, c.db.get_custom_config_product(c.alpha_id))
        elif entry == 'apply':
            await closure(username, '_custom_config_apply_username')(msg, state, 'synthetic-name')
        elif entry == 'start':
            await closure(find_handler(c.router, 'callback_query', 'cb_custom_config_start'), 'custom_config_start')(msg, state)
        elif entry == 'random':
            call = FakeCallbackQuery(log, FakeUser(USER_ID), 'custom_config_random_username', msg)
            await find_handler(c.router, 'callback_query', 'cb_custom_config_random_username')(call, state)
        else:
            await username(msg, state)
        assert effects == [], 'custom admission crossed namespace/server/pricing boundary'
        assert await state.get_state() == CustomConfigFlow.waiting_username.state
        assert await state.get_data() == data, 'custom admission changed FSM before refusal'
        assert len(log.events) == 1 and 'composite' in (log.events[0].text or '').lower()
        assert 'SECRET-CUSTOM-PLAN' not in str(log.events) + caplog.text
        assert 'synthetic-name' not in str(log.events) + caplog.text
    asyncio.run(run())
    assert dump(c.db) == before


@pytest.mark.parametrize('representation', ['dict', 'sqlite'])
@pytest.mark.parametrize('entry', ['duration', 'volume'])
def test_composite_invalid_custom_terms_refused(catalog, representation, entry):
    """A repeated finalizer check cannot mask late admission after term validation."""
    c = catalog
    c.configure(overrides={c.alpha_id: 'composite'}, representation=representation)
    before = dump(c.db)
    async def run():
        log = TelegramLog()
        state = make_state(USER_ID)
        selected_state = CustomConfigFlow.waiting_duration if entry == 'duration' else CustomConfigFlow.waiting_volume
        data = {'product_id': c.alpha_id, 'panel_server_id': c.s1, 'sentinel': 'keep'}
        await state.set_state(selected_state)
        await state.set_data(data)
        msg = FakeMessage(log, USER_ID, from_user=FakeUser(USER_ID), text='bad')
        await find_handler(c.router, 'message', 'custom_config_receive_' + entry)(msg, state)
        assert len(log.events) == 1 and log.events[0].text == 'composite_unsupported'
        assert await state.get_state() == selected_state.state and await state.get_data() == data
    asyncio.run(run())
    assert dump(c.db) == before


from tests.integration.test_composite_telegram_inline_stock_alerts import shop, setup as stock_setup, invoke as stock_invoke, used as stock_used, BUYER, REFERRER


@pytest.mark.parametrize('representation', ['dict', 'sqlite'])
@pytest.mark.parametrize('kind', [None, 'legacy'])
def test_legacy_inline_ai_purchase_is_admitted(shop, monkeypatch, representation, kind):
    """Assert admission before dereferencing state, so overstrict guards fail clearly."""
    c = shop
    stock_setup(c, monkeypatch, representation, kind, remaining=1)
    stock_invoke(c, 'ai')
    order = c.db.get_order(1)
    assert order is not None, 'valid legacy AI purchase was refused before order creation'
    assert (order['status'], order['quantity'], order['wallet_used'], order['final_price']) == ('approved', 1, 100000, 0)
    assert c.db.get_wallet_credit(BUYER) == 900000
    assert stock_used(c)[0] == (1, 1, BUYER, 1)
    assert c.db.get_wallet_credit(REFERRER) == 13000
