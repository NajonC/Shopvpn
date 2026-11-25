"""R22 singleton: mixed real open rows admitted before an actionable render."""
import asyncio
import copy
import pytest
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser
from tests.integration.test_composite_telegram_termination import termination
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker
from tests.integration.test_composite_ai_catalog_legacy import dump
import keyboards


@pytest.mark.parametrize('marker', ['request', 'later', 'legacy', None, 'unrelated'])
def test_open_request_selectors(termination, monkeypatch, marker):
    c = termination
    req = produced(c)
    c.stored_rid = rid = req['id']
    sibling = c.db.create_reseller_request(6102, 0, 'Ordinary fixed', 0, 'fixed_product', c.sibling, 2)
    c.db.set_reseller_request_status(sibling, 'awaiting_payment_review')
    volume = c.db.create_reseller_request(6103, 12, 'Ordinary freeform', 0, 'volume_credit')
    closed = c.db.create_reseller_request(6104, 0, 'Closed', 0, 'fixed_product', c.sibling, 2)
    c.db.set_reseller_request_status(closed, 'cancelled')
    select_marker(c, marker)
    original = c.db.list_open_reseller_requests()
    assert [r['id'] for r in original] == [volume, sibling, rid]
    expected = [volume, sibling] if marker in ('request', 'later') else [volume, sibling, rid]
    sql = dump(c.db)
    fsms = copy.deepcopy(c.fsms())
    c.trace.clear(); c.events.clear(); c.effects.clear(); c.log.events.clear()
    rendered = []; keyboard_inputs = []
    real_keyboard = keyboards.reseller_requests_open_kb
    def keyboard(rows):
        keyboard_inputs.append(([r['id'] for r in rows], dump(c.db), c.fsms()))
        return real_keyboard(rows)
    monkeypatch.setattr(keyboards, 'reseller_requests_open_kb', keyboard)
    class Message(FakeMessage):
        async def edit_text(self, text, **kw):
            rendered.append((self.chat.id, self.message_id, text, kw, dump(c.db), c.fsms(), copy.copy(c.log.events)))
            return await super().edit_text(text, **kw)
    message = Message(c.log, 9001, from_user=FakeUser(9001), message_id=872)
    call = FakeCallbackQuery(c.log, FakeUser(9001), 'adm_reseller_requests_menu', message)
    asyncio.run(c.router.propagate_event('callback_query', call, bot=c.bot))
    assert dump(c.db) == sql and c.fsms() == fsms and c.events == [] and c.effects == [] and c.trace == [], 'open menu must not mutate SQL/FSM/audit'
    if marker in ('request', 'later'):
        assert any(e.kind == 'callback_answer' and e.show_alert and 'composite' in (e.text or '').lower() for e in c.log.events), 'explicit composite open-row exclusion'
        assert rendered and any(e.kind == 'callback_answer' and e.show_alert and 'composite' in (e.text or '').lower() for e in rendered[0][-1]), 'composite exclusion before replace_admin_view publication'
    else:
        assert not any('composite' in (e.text or '').lower() for e in c.log.events), 'ordinary mixed open menu permitted'
    assert [e.kind for e in c.log.events] == (['callback_answer'] if marker in ('request', 'later') else []) + ['edit_text', 'callback_answer'], 'exact refusal/render/acknowledgment order and counts'
    assert len(rendered) == 1 and rendered[0][:2] == (9001, 872), 'exact admin recipient and existing message identity'
    assert keyboard_inputs == [(expected, sql, fsms)], 'exact eligible rows before actionable keyboard'
    target, mid, text, kw, sql_at_render, fsm_at_render, prior = rendered[0]
    assert sql_at_render == sql and fsm_at_render == fsms
    assert text == f'📋 درخواست‌های باز نمایندگی ({len(expected)} مورد):\n\nبا «کنسل دستی» می‌توانید یک درخواست را در هر مرحله‌ای که هست (بدون توضیح یا اطلاع‌رسانی رد رسمی) لغو کنید.', 'exact eligible open-row displayed count and text'
    buttons = [b for row in kw['reply_markup'].inline_keyboard for b in row]
    controls = [b.callback_data for b in buttons if b.callback_data.startswith('resreq_admin_cancel:')]
    assert controls == [f'resreq_admin_cancel:{i}' for i in expected], 'exact eligible legacy cancellation callback identities'
    labels = [b.text for b in buttons if b.callback_data == 'noop']
    rows = {r['id']: r for r in original}
    status = {'pending_review': '🟡 در انتظار بررسی', 'awaiting_payment_review': '🟣 رسید ارسال‌شده', 'awaiting_bot_info': '🔵 منتظر اطلاعات بات'}
    assert labels == [f"#{i} | {status[rows[i]['status']]} | کاربر {rows[i]['user_id']} | {rows[i]['volume_gb']:,} گیگ" for i in expected], 'exact eligible row owner/status labels'
    assert [b.callback_data for b in buttons[-2:]] == ['adm_reseller_requests_menu', 'adm_cat:daily'], 'ordinary refresh and back controls retained'
    assert c.log.events[-1].kind == 'callback_answer' and not c.log.events[-1].show_alert and c.log.events[-1].text is None, 'normal menu acknowledgment after render'
