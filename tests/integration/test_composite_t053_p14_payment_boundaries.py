"""Orchestrator-owned finalizer and receipt-read guards, real SQL and handlers."""
import asyncio

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()

from states import CustomConfigFlow
from tests._harness.legacy_bot import FakeMessage, FakeUser, FakeFile, RecordingBot, TelegramLog, find_handler, make_state
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_custom_selection_guards import catalog, USER_ID
from tests.integration.test_composite_telegram_custom_wallet_guards import prepare as wallet_prepare, initial, LINK
from tests.integration.test_composite_telegram_custom_card_entry_guards import prepare as receipt_prepare, data as receipt_data
from tests.integration.test_composite_telegram_payment_policies import closure


@pytest.mark.parametrize('representation', ['dict', 'sqlite'])
@pytest.mark.parametrize('kind', [None, 'legacy', 'composite'])
def test_direct_finalizer_before_money_or_provider(catalog, monkeypatch, representation, kind, caplog):
    c = catalog
    wallet_prepare(c, monkeypatch, representation, kind, path='choice', wallet=1500)
    effects = []
    original = c.db.get_panel_server
    def server(*args, **kwargs):
        effects.append('server')
        return original(*args, **kwargs)
    monkeypatch.setattr(c.db, 'get_panel_server', server)
    before = dump(c.db)

    async def run():
        state = make_state(USER_ID)
        await state.set_state(CustomConfigFlow.waiting_duration)
        data = initial(c)
        await state.set_data(data)
        log = TelegramLog()
        msg = FakeMessage(log, USER_ID, from_user=FakeUser(USER_ID))
        msg.bot = RecordingBot(log)
        fn = closure(find_handler(c.router, 'message', 'custom_config_receive_volume'), '_custom_config_finalize_order')
        await fn(msg, state, 30)
        if kind == 'composite':
            assert effects == [] and c.provider_calls == [] and c.debits == [], 'direct finalizer crossed money/server/provider boundary'
            assert dump(c.db) == before
            assert await state.get_state() == CustomConfigFlow.waiting_duration.state
            assert await state.get_data() == data
            assert len(log.events) == 1 and log.events[0].text == 'composite_unsupported'
            assert 'newname' not in str(log.events) + caplog.text and LINK not in str(log.events) + caplog.text
        else:
            orders = c.db.get_user_orders(USER_ID)
            assert len(orders) == 1
            o = orders[0]
            assert (o['status'], o['base_price'], o['wallet_used'], o['final_price'], o['custom_product_id']) == ('approved', 1000, 1000, 0, c.alpha_id)
            assert c.db.get_wallet_credit(USER_ID) == 500 and c.debits == [(USER_ID, -1000)]
            assert c.provider_calls == [('factory', c.s1, '3xui'), ('create', 'newname', 10, 30)]
            configs = c.db.get_custom_configs_for_user(USER_ID)
            assert len(configs) == 1 and configs[0]['order_id'] == o['id'] and configs[0]['subscription_url'] == LINK
            assert await state.get_state() is None and await state.get_data() == {}
    asyncio.run(run())


@pytest.mark.parametrize('representation', ['dict', 'sqlite'])
@pytest.mark.parametrize('marker', ['order', 'product'])
def test_receipt_admission_before_media_read(catalog, representation, marker, caplog):
    c = catalog
    receipt_prepare(c, representation, order_kind='composite' if marker == 'order' else None,
                    product_kind='composite' if marker == 'product' else None)
    reads = []
    class MediaMessage(FakeMessage):
        def __getattribute__(self, name):
            if name in ('photo', 'document'):
                reads.append(name)
            return super().__getattribute__(name)
    before = dump(c.db)
    async def run():
        state = make_state(USER_ID)
        await state.set_state(CustomConfigFlow.waiting_receipt)
        await state.set_data(receipt_data(c))
        log = TelegramLog()
        msg = MediaMessage(log, USER_ID, from_user=FakeUser(USER_ID), photo=[FakeFile('synthetic-sensitive-receipt')])
        bot = RecordingBot(log)
        await find_handler(c.router, 'message', 'receive_custom_config_receipt')(msg, state, bot)
        assert reads == [], 'receipt media read before composite admission'
        assert dump(c.db) == before
        assert await state.get_state() == CustomConfigFlow.waiting_receipt.state
        assert await state.get_data() == receipt_data(c)
        assert len(log.events) == 1 and log.events[0].text == 'composite_unsupported'
        assert 'synthetic-sensitive-receipt' not in str(log.events) + caplog.text
    asyncio.run(run())
