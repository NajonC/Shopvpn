"""T050kh/ki: four independent renewal invoice callers, synthetic provider results."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_renewal_checkout import checkout,prepare,BUYER
from tests.integration.test_composite_telegram_renewal_cards import payment,state
from tests.integration.test_composite_telegram_service_reads import services
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,find_handler
import handlers_user
ENTRIES=['crypto','abangateway','blupal','noapay']

def setup(c,monkeypatch,entry,marker='custom',kind=None,representation='dict',mode='full'):
 prepare(c,marker if marker!='renewal' else 'custom',kind if marker!='renewal' else None,representation)
 payment(c,mode,'config' if marker in ('config','order') else 'custom')
 if marker=='renewal':c.renewal_kind=kind
 c.db.set_setting('miniapp_tenant_id','synthetic-main');c.invoices=[];c.fail_invoice=False;c.invoice_id=None
 if entry!='crypto':
  create=getattr(c.db,'create_'+entry+'_invoice');create('decoy','order',999,BUYER,1,1)
  c.invoice_id=create('selected','order',c.payment_order,BUYER,2000,20000)
 async def invoice(db,*args,**kw):
  c.invoices.append((db is c.db,args,kw))
  if c.fail_invoice:raise getattr(getattr(handlers_user,entry+'_payment'),{'crypto':'CryptoPaymentError','abangateway':'AbanGatewayPaymentError','blupal':'BluPalPaymentError','noapay':'NoapayPaymentError'}[entry])('synthetic invoice failure')
  if entry=='crypto':return {'invoice_url':'https://pay.example.invalid/crypto'}
  return {('invoice_token' if entry=='noapay' else 'invoice_id'):'selected','payment_url':'https://pay.example.invalid/'+entry}
 monkeypatch.setattr(getattr(handlers_user,entry+'_payment'),'create_invoice_for',invoice)

def invoke(c,entry):
 async def run():
  log=TelegramLog();c.events=log.events;user=FakeUser(BUYER);msg=FakeMessage(log,BUYER,from_user=user)
  call=FakeCallbackQuery(log,user,'pay_'+entry,msg)
  await find_handler(c.router,'callback_query','cb_pay_'+entry+'_renewal')(call,c.state)
  return log.events
 return asyncio.run(run())

@pytest.mark.parametrize('entry',ENTRIES)
@pytest.mark.parametrize('marker',['renewal','custom','config','order'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_composite_before_renewal_invoice(checkout,monkeypatch,entry,marker,representation):
 c=checkout;setup(c,monkeypatch,entry,marker,'composite',representation);before=dump(c.db);st=state(c)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,entry)
 assert c.invoices==[] and c.events==[] and c.effects==[] and c.calls==[]
 assert dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('entry',ENTRIES)
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('target',['custom','config'])
def test_legacy_exact_invoice_and_result(checkout,monkeypatch,entry,kind,target):
 c=checkout;setup(c,monkeypatch,entry,target,kind,'sqlite');c.renewal_kind=kind;before=dump(c.db);st=state(c);events=invoke(c,entry)
 assert c.invoices==[(True,('synthetic-main',BUYER,'order',c.payment_order,2000),{'order_name':f'تمدید سرویس #{c.payment_order}'})]
 assert [e.kind for e in events]==['callback_answer','message_answer']
 buttons=[b for row in events[1].reply_markup.inline_keyboard for b in row]
 assert buttons[0].url=='https://pay.example.invalid/'+entry
 if entry=='crypto':assert len(buttons)==1 and '۸۰' in events[1].text
 else:assert len(buttons)==2 and buttons[1].callback_data==f"check_{'aban' if entry=='abangateway' else entry}:{c.invoice_id}"
 assert 'تمدید' in events[1].text and dump(c.db)==before and state(c)==st and c.effects==[] and c.calls==[]

@pytest.mark.parametrize('entry',ENTRIES)
def test_unrelated_composite_invoice_allowed(checkout,monkeypatch,entry):
 c=checkout;setup(c,monkeypatch,entry,'unrelated','composite');invoke(c,entry);assert len(c.invoices)==1

@pytest.mark.parametrize('entry',ENTRIES)
@pytest.mark.parametrize('reason',['missing','approved'])
def test_ineligible_invoice_no_effect(checkout,monkeypatch,entry,reason):
 c=checkout;setup(c,monkeypatch,entry)
 if reason=='missing':asyncio.run(c.state.set_data({'sentinel':'retain'}))
 else:c.db.approve_renewal_order(c.payment_order)
 c.effects.clear();before=dump(c.db);st=state(c);events=invoke(c,entry)
 assert len(events)==1 and events[0].show_alert and not c.invoices
 assert dump(c.db)==before and state(c)==st and c.effects==[]

@pytest.mark.parametrize('entry',ENTRIES)
def test_invoice_error_no_success_publication(checkout,monkeypatch,entry):
 c=checkout;setup(c,monkeypatch,entry);c.fail_invoice=True;before=dump(c.db);st=state(c);events=invoke(c,entry)
 assert len(c.invoices)==1 and [e.kind for e in events]==['callback_answer','message_answer']
 assert events[1].text=='⚠️ synthetic invoice failure' and events[1].reply_markup is None
 assert dump(c.db)==before and state(c)==st
