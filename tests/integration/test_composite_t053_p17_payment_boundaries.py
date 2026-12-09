"""Owner-written independent renewal continuation and reverse-link checks."""
import asyncio
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery, FakeMessage, FakeFile, FakeUser, RecordingBot,
    TelegramLog, find_handler, make_state, use_synthetic_bot_settings,
)

use_synthetic_bot_settings()
import handlers_user
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_renewal_parent_guards import (
    _db_templates, _setup_env, _make_pending_renewal, _seed_gateway_invoice_row,
    _mark_composite, _state_snapshot, BUYER, FOREIGN,
)

CALLERS = ['card2card', 'card_auto', 'crypto', 'abangateway', 'blupal',
           'noapay', 'customgw', 'phone', 'receipt']


@pytest.mark.parametrize('caller', CALLERS)
@pytest.mark.parametrize('origin', ['composite', 'legacy', 'foreign'])
def test_reverse_bank_continuation(tmp_path, monkeypatch, _db_templates, caller, origin):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        with s.db._get_conn() as conn:
            conn.execute('UPDATE configs SET order_id=NULL,assigned_user_id=? WHERE id=?', (BUYER, s.leg_cid))
            if origin == 'foreign':
                conn.execute('UPDATE orders SET user_id=? WHERE id=?', (FOREIGN, s.leg_oid))
        if origin != 'legacy':
            _mark_composite(s.db, 'orders', s.leg_oid)
        oid = _make_pending_renewal(s.db, 'config', s.leg_cid, 'time')
        if caller in ['crypto', 'abangateway', 'blupal', 'noapay']:
            _seed_gateway_invoice_row(s.db, caller, oid)
        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_customgw_phone
                                   if caller == 'phone' else handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({'order_id': oid, 'customgw_gateway_id': s.gid_phone,
                                   'sentinel': 'retain'}))
        spies.effects.clear()
        spies.invoices.clear()
        before, st = dump(s.db), _state_snapshot(state)
        log = TelegramLog()
        user = FakeUser(BUYER)
        msg = FakeMessage(log, BUYER, from_user=user, photo=[FakeFile('synthetic-photo')])
        msg.contact = SimpleNamespace(user_id=BUYER, phone_number='+15550009999')
        if caller == 'receipt':
            coro = find_handler(router, 'message', 'receive_renewal_receipt')(msg, state, RecordingBot(log))
        elif caller == 'phone':
            coro = find_handler(router, 'message', 'receive_customgw_phone_renewal')(msg, state)
        else:
            data = f'pay_customgw:{s.gid_direct}' if caller == 'customgw' else 'pay_' + caller
            coro = find_handler(router, 'callback_query', 'cb_pay_' + caller + '_renewal')(
                FakeCallbackQuery(log, user, data, msg), state)
        if origin == 'composite':
            with pytest.raises(ValueError, match='^composite_unsupported$'):
                asyncio.run(coro)
            assert log.events == [] and spies.effects == [] and spies.invoices == []
            assert dump(s.db) == before and _state_snapshot(state) == st
        else:
            asyncio.run(coro)
            assert log.events
            if caller == 'card_auto':
                inv = s.db.get_pending_card_to_card_invoice_for_ref('order', oid)
                assert inv['status'] == 'pending' and inv['base_amount_toman'] == 2000
            elif caller == 'receipt':
                assert s.db.get_order(oid)['receipt_file_id'] == 'synthetic-photo'
                assert _state_snapshot(state) == (None, {})
            elif caller != 'card2card':
                assert len(spies.invoices) == 1
            assert s.db.get_wallet_credit(BUYER) == 50000
    finally:
        s.db.close()


@pytest.mark.parametrize('media', ['photo', 'document'])
def test_receipt_refused_before_media_access(tmp_path, monkeypatch, _db_templates, media):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        _mark_composite(s.db, 'orders', s.leg_oid)
        with s.db._get_conn() as conn:
            conn.execute('UPDATE configs SET order_id=NULL,assigned_user_id=? WHERE id=?', (BUYER, s.leg_cid))
        oid = _make_pending_renewal(s.db, 'config', s.leg_cid, 'time')
        state = make_state(BUYER)
        asyncio.run(state.set_state(handlers_user.RenewalFlow.waiting_receipt))
        asyncio.run(state.set_data({'order_id': oid}))
        reads = []

        class ObservedMessage(FakeMessage):
            def __getattribute__(self, name):
                if name in {'photo', 'document'}:
                    reads.append(name)
                return super().__getattribute__(name)

        log = TelegramLog()
        msg = ObservedMessage(log, BUYER, from_user=FakeUser(BUYER),
                              **{media: [FakeFile('synthetic')] if media == 'photo' else FakeFile('synthetic')})
        reads.clear()
        before, st = dump(s.db), _state_snapshot(state)
        spies.effects.clear()
        with pytest.raises(ValueError, match='^composite_unsupported$'):
            asyncio.run(find_handler(router, 'message', 'receive_renewal_receipt')(msg, state, RecordingBot(log)))
        assert reads == [] and log.events == [] and spies.effects == []
        assert dump(s.db) == before and _state_snapshot(state) == st
    finally:
        s.db.close()
