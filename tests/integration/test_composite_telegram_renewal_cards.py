"""T050kg: independent renewal manual/automatic card callers and reservation."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_renewal_checkout import checkout,prepare,BUYER
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,find_handler
from tests.integration.test_composite_telegram_service_reads import services
import handlers_user


def payment(c,mode='full',target='custom'):
 c.db.create_card_to_card_card('FAKE-CARD-NUMBER','Synthetic Holder','Synthetic Bank')
 for k,v in [('card_number','FAKE-CARD-NUMBER'),('card_holder','Synthetic Holder'),('card_msg_autodelete_seconds','0'),('card_to_card_auto_timeout_minutes','23')]:c.db.set_setting(k,v)
 c.payment_order=c.db.create_renewal_order(BUYER,target,c.custom if target=='custom' else c.cid,mode,17 if mode!='time' else 0,30 if mode!='volume' else 0,3000,1000)
 asyncio.run(c.state.set_state(handlers_user.RenewalFlow.waiting_receipt));asyncio.run(c.state.set_data({'sentinel':'retain','order_id':c.payment_order}));c.effects.clear()

def invoke(c,auto=False):
 async def run():
  log=TelegramLog();c.events=log.events;user=FakeUser(BUYER);message=FakeMessage(log,BUYER,from_user=user);call=FakeCallbackQuery(log,user,'pay_card_auto' if auto else 'pay_card2card',message)
  await find_handler(c.router,'callback_query','cb_pay_card_auto_renewal' if auto else 'cb_pay_card2card_renewal')(call,c.state)
  return log.events
 return asyncio.run(run())

def state(c):return (asyncio.run(c.state.get_state()),asyncio.run(c.state.get_data()))

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['renewal','custom','config','order'])
def test_auto_composite_renewal_before_reservation(checkout,representation,marker):
 c=checkout;prepare(c,marker if marker!='renewal' else 'custom','composite' if marker!='renewal' else None,representation);payment(c,target='custom' if marker in ('custom','renewal') else 'config')
 if marker=='renewal':c.renewal_kind='composite'
 before=dump(c.db);st=state(c)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,True)
 assert c.events==[] and c.effects==[] and c.calls==[] and dump(c.db)==before and state(c)==st
 assert c.db.get_pending_card_to_card_invoice_for_ref('order',c.payment_order) is None

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('mode',['volume','time'])
@pytest.mark.parametrize('marker',['renewal','custom'])
def test_manual_composite_addon_before_details(checkout,representation,mode,marker):
 c=checkout;prepare(c,'custom','composite' if marker=='custom' else None,representation);payment(c,mode)
 if marker=='renewal':c.renewal_kind='composite'
 before=dump(c.db);st=state(c)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c)
 assert c.events==[] and c.effects==[] and c.calls==[] and dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_manual_full_renewal_details_allowed(checkout,representation,kind):
 c=checkout;prepare(c,representation=representation);payment(c);c.renewal_kind=kind;before=dump(c.db);st=state(c);events=invoke(c)
 assert [e.kind for e in events]==['callback_answer','message_answer']
 text=events[1].text
 assert text.startswith('🔄 تمدید کامل') and '1,000' in text
 assert '💳 شماره کارت: `FAKE-CARD-NUMBER`' in text and '👤 به نام: Synthetic Holder' in text
 assert '💰 مبلغ (تومان): `2000` (2,000 تومان)' in text and '💰 مبلغ (ریال): `20000` (20,000 ریال)' in text
 assert c.db.get_pending_card_to_card_invoice_for_ref('order',c.payment_order) is None
 assert dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('mode',['full','volume','time'])
def test_legacy_auto_exact_invoice_details_reentry(checkout,representation,kind,mode):
 c=checkout;prepare(c,'custom',kind,representation);payment(c,mode);c.renewal_kind=kind;st=state(c);original=dict(c.db.get_order(c.payment_order));events=invoke(c,True)
 invoice=c.db.get_pending_card_to_card_invoice_for_ref('order',c.payment_order);assert invoice is not None
 assert (invoice['user_id'],invoice['base_amount_toman'],invoice['status'])==(BUYER,2000,'pending')
 amount=invoice['amount_toman'];assert 100<=amount-2000<=999
 assert [e.kind for e in events]==['callback_answer','message_answer']
 assert 'FAKE-CARD-NUMBER' in events[1].text and 'Synthetic Holder' in events[1].text and 'Synthetic Bank' in events[1].text
 assert f'`{amount}`' in events[1].text and f'`{amount*10}`' in events[1].text and '23 دقیقه' in events[1].text and '1,000' in events[1].text
 assert events[1].reply_markup.inline_keyboard[0][0].callback_data==f"check_c2c:{invoice['id']}"
 before=dump(c.db);again=invoke(c,True)
 assert dump(c.db)==before and state(c)==st and dict(c.db.get_order(c.payment_order))==original
 assert again[1].text==events[1].text

@pytest.mark.parametrize('auto',[False,True])
@pytest.mark.parametrize('reason',['disabled','approved','missing'])
def test_card_ineligible_no_effect(checkout,auto,reason):
 c=checkout;prepare(c);payment(c)
 if reason=='disabled':c.db.set_setting('card_to_card_auto_enabled' if auto else 'card_to_card_enabled','0')
 elif reason=='approved':c.db.approve_renewal_order(c.payment_order)
 else:asyncio.run(c.state.set_data({'sentinel':'retain'}))
 c.effects.clear();before=dump(c.db);st=state(c);events=invoke(c,auto)
 assert len(events)==1 and events[0].show_alert
 assert dump(c.db)==before and state(c)==st and c.effects==[]

@pytest.mark.parametrize('auto',[False,True])
def test_unrelated_composite_allows_renewal_card(checkout,auto):
 c=checkout;prepare(c,'unrelated','composite');payment(c);assert invoke(c,auto)
 assert (c.db.get_pending_card_to_card_invoice_for_ref('order',c.payment_order) is not None)==auto

@pytest.mark.parametrize('mode',['volume','time'])
@pytest.mark.parametrize('kind',[None,'legacy'])
def test_legacy_manual_addon_details(checkout,mode,kind):
 c=checkout;prepare(c,'custom',kind);payment(c,mode);c.renewal_kind=kind;before=dump(c.db);st=state(c);events=invoke(c)
 assert events[1].text.startswith('🔄 تمدید '+('حجم' if mode=='volume' else 'زمان')+' سرویس\n')
 assert '`2000`' in events[1].text and '`20000`' in events[1].text
 assert c.db.get_pending_card_to_card_invoice_for_ref('order',c.payment_order) is None
 assert dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_manual_full_composite_target_details_allowed(checkout,representation):
 c=checkout;prepare(c,'custom','composite',representation);payment(c);before=dump(c.db);st=state(c);events=invoke(c)
 assert events[1].text.startswith('🔄 تمدید کامل سرویس\n') and '`2000`' in events[1].text and '`20000`' in events[1].text
 assert c.db.get_pending_card_to_card_invoice_for_ref('order',c.payment_order) is None
 assert dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['config','order'])
def test_manual_composite_pool_time_before_details(checkout,representation,marker):
 c=checkout;prepare(c,marker,'composite',representation);payment(c,'time','config');before=dump(c.db);st=state(c)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c)
 assert c.events==[] and c.effects==[] and c.calls==[] and dump(c.db)==before and state(c)==st
