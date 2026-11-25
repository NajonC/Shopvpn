"""R26/R27: authentic compact later-item admission at each live payment entry.

Original16 request-marker and dispatch controls are dependencies, not new primaries.
Only one accepted receipt media transport is needed at this independent caller.
"""
import asyncio
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests._harness.legacy_bot import FakeMessage, FakeUser, FakeCallbackQuery, FakeFile, RecordingBot, TelegramLog, make_state, find_handler, callback_rows
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker
from tests.integration.test_composite_ai_catalog_legacy import dump


@pytest.mark.parametrize('entry', ['choose', 'phone', 'receipt'])
@pytest.mark.parametrize('marker', ['later', 'legacy', None, 'unrelated', 'nonfixed'])
def test_payment_later(initial_supply, monkeypatch, entry, marker):
    c = initial_supply
    req = produced(c); rid = req['id']; c.stored_rid = rid
    c.db.set_reseller_request_status(rid, 'awaiting_payment', price_toman=120000, payment_method='card')
    sibling = c.db.create_reseller_request(6102, 0, 'Untouched', tier_code='vip')
    select_marker(c, marker)
    if marker == 'nonfixed':
        c.db.set_reseller_request_status(rid, 'awaiting_payment', supply_model='volume_credit', supply_product_id=None, supply_qty=None, request_text='Freeform request')
        with c.db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?", (rid,))
            conn.execute("UPDATE products SET service_kind='composite'")
    for key, value in {'miniapp_tenant_id': 'synthetic-tenant', 'card_number': 'SYNTHETIC-CARD', 'card_holder': 'Synthetic Holder'}.items():
        c.db.set_setting(key, value)
    monkeypatch.setattr(c.db, 'get_effective_reseller_payment_methods', lambda req: ['custom:plain', 'custom:phone', 'card'])
    monkeypatch.setattr(c.db, 'get_payment_methods_catalog', lambda *a: [{'key': m, 'min_amount': 1} for m in ['custom:plain', 'custom:phone', 'card']])
    monkeypatch.setattr(handlers_user.custom_gateway_payment, 'gateway_requires_phone', lambda db, key: key == 'phone')
    router = handlers_user.create_user_router(c.db, is_main_bot=True)
    selected_before = dict(c.db.get_reseller_request(rid))
    before = dump(c.db); old_sibling = dict(c.db.get_reseller_request(sibling)); trace = []; sends = []
    real_status = c.db.set_reseller_request_status
    def status(*a, **kw):
        trace.append(('status', a, kw)); return real_status(*a, **kw)
    monkeypatch.setattr(c.db, 'set_reseller_request_status', status)
    real_receipt = c.db.set_reseller_request_receipt
    def receipt(*a, **kw):
        trace.append(('receipt', a, kw)); return real_receipt(*a, **kw)
    monkeypatch.setattr(c.db, 'set_reseller_request_receipt', receipt)
    async def scenario():
        state = make_state(OWNER); initial = {'keep': 7}
        if entry == 'phone':
            initial.update(resreq_payment_id=rid, resreq_payment_method='custom:phone')
        initial_state = 'ResellerRequestFlow:waiting_payment_phone' if entry == 'phone' else 'preserved' if entry == 'choose' else None
        await state.set_state(initial_state); await state.update_data(**initial)
        log = TelegramLog(); bot = RecordingBot(log)
        msg = FakeMessage(log, OWNER, from_user=FakeUser(OWNER), text='09123456789', photo=[FakeFile('small'), FakeFile('synthetic-photo')]); msg.bot = bot
        async def invoice(*a, **kw):
            trace.append(('invoice', a, kw, dict(c.db.get_reseller_request(rid)), await state.get_state(), await state.get_data()))
            return {'invoice_url': 'https://invoice.example.invalid/pay'}
        monkeypatch.setattr(handlers_user.custom_gateway_payment, 'create_invoice_for', invoice)
        async def photo(chat_id, file_id, caption=None, **kw):
            sends.append((chat_id, file_id, caption, kw, dict(c.db.get_reseller_request(rid))))
            return await RecordingBot(log).send_photo(chat_id, file_id, caption=caption, **kw)
        bot.send_photo = photo
        name = {'choose': 'reseller_request_choose_payment', 'phone': 'reseller_request_payment_phone', 'receipt': 'reseller_request_receipt_catch'}[entry]
        fn = find_handler(router, 'callback_query' if entry == 'choose' else 'message', name)
        call = FakeCallbackQuery(log, FakeUser(OWNER), 'respay:custom:plain', msg)
        args = (call, state, bot) if entry == 'choose' else (msg, state) if entry == 'phone' else (msg, state, bot)
        error = None
        try: await fn(*args)
        except ValueError as exc: error = str(exc)
        assert dict(c.db.get_reseller_request(sibling)) == old_sibling, 'selected payment sibling retained'
        if marker == 'later':
            assert trace == [] and sends == [] and dump(c.db) == before, 'composite later payment reached SQL/invoice/file/forward'
            assert error == 'composite_unsupported', 'explicit later payment composite reason'
            assert log.events == [] and await state.get_state() == initial_state and await state.get_data() == initial, 'refused payment retains FSM and publication'
            return
        assert error is None, 'permitted payment remains allowed'
        row = dict(c.db.get_reseller_request(rid)); label = f'هزینه نمایندگی #{rid}'
        if entry == 'receipt':
            assert trace == [('receipt', (rid, 'synthetic-photo', 'photo'), {}), ('status', (rid, 'awaiting_payment_review'), {'receipt_file_id': 'synthetic-photo', 'receipt_type': 'photo'})], 'exact selected receipt file/type target'
            assert (row['receipt_file_id'], row['receipt_type'], row['status']) == ('synthetic-photo', 'photo', 'awaiting_payment_review'), 'exact persisted receipt review state'
            assert len(sends) == 1, 'one receipt forwarded'
            uid, file_id, caption, kw, at_send = sends[0]
            assert (uid, file_id, caption) == (9001, 'synthetic-photo', f'💳 رسید پرداخت درخواست نمایندگی #{rid}\n👤 کاربر: {OWNER}\n💰 مبلغ: 120,000 تومان'), 'exact receipt recipient payload'
            assert at_send == row, 'receipt status persisted before forwarding'
            assert callback_rows(kw['reply_markup']) == [[f'resreq_payok:{rid}'], [f'resreq_payreject:{rid}']], 'exact selected receipt controls'
            assert await state.get_state() is None and await state.get_data() == initial
        else:
            key = 'phone' if entry == 'phone' else 'plain'
            expected = (c.db, 'synthetic-tenant', OWNER, key, 'reseller_request', rid, 120000, label)
            assert [t[0] for t in trace] == (['status', 'invoice'] if entry == 'choose' else ['invoice']), 'selected method SQL before invoice'
            if entry == 'choose': assert trace[0] == ('status', (rid, 'awaiting_payment'), {'payment_method': 'custom:plain'}), 'exact selected payment method SQL'
            event = trace[-1]
            assert event[1:3] == (expected, {'customer_phone': '09123456789'} if entry == 'phone' else {}), 'exact tenant requester kind rid amount label phone'
            assert event[3] == row and row['status'] == 'awaiting_payment' and row['payment_method'] == ('card' if entry == 'phone' else 'custom:plain'), 'persisted selected method at invoice creation'
            assert event[4:] == (initial_state, initial), 'old FSM retained during invoice creation'
            assert await state.get_state() == (None if entry == 'phone' else initial_state) and await state.get_data() == ({} if entry == 'phone' else initial), 'phone clear follows invoice'
            urls = [b.url for e in log.events if e.reply_markup for rr in e.reply_markup.inline_keyboard for b in rr]
            assert 'https://invoice.example.invalid/pay' in urls and all(e.chat_id in (OWNER, None) for e in log.events), 'exact invoice publication to requester'
        ignored = {'updated_at', 'payment_method'} if entry == 'choose' else {'updated_at', 'receipt_file_id', 'receipt_type', 'status'} if entry == 'receipt' else set()
        assert {k:v for k,v in row.items() if k not in ignored} == {k:v for k,v in selected_before.items() if k not in ignored}, 'selected payment retains unrelated fields'
        if entry == 'phone': assert dump(c.db) == before, 'phone retains SQL'
        assert c.effects == [], 'payment does not provision or grant'
    c.effects.clear(); c.events.clear(); c.messages.clear()
    asyncio.run(scenario())
