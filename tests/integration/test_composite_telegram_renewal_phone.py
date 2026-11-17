"""T050kj: initial/direct/prompt and resumed phone renewal admission."""
import asyncio
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_telegram_renewal_checkout import checkout,prepare,BUYER
from tests.integration.test_composite_telegram_renewal_cards import payment,state
from tests.integration.test_composite_telegram_service_reads import services
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,find_handler
import handlers_user

def setup(c,monkeypatch,entry,marker='custom',kind=None,representation='dict'):
 prepare(c,marker if marker!='renewal' else 'custom',kind if marker!='renewal' else None,representation);payment(c,target='config' if marker in ('config','order') else 'custom')
 if marker=='renewal':c.renewal_kind=kind
 c.db.set_setting('miniapp_tenant_id','synthetic-main');c.invoices=[]
 c.gid=c.db.create_custom_gateway('synthetic','Synthetic Gateway',{'require_customer_phone':entry!='direct'},enabled=True)
 if entry=='resume':
  asyncio.run(c.state.update_data(customgw_gateway_id=c.gid));asyncio.run(c.state.set_state(handlers_user.RenewalFlow.waiting_customgw_phone))
 async def invoice(db,*args,**kw):c.invoices.append((db is c.db,args,kw));return {'invoice_url':'https://pay.example.invalid/custom'}
 monkeypatch.setattr(handlers_user.custom_gateway_payment,'create_invoice_for',invoice)
 c.transitions=[];real=c.state.set_state
 async def tracked(state=None):c.transitions.append(state.state if hasattr(state,'state') else state);await real(state)
 monkeypatch.setattr(c.state,'set_state',tracked)

def invoke(c,entry,contact=True):
 async def run():
  log=TelegramLog();c.events=log.events;u=FakeUser(BUYER);msg=FakeMessage(log,BUYER,from_user=u);msg.contact=SimpleNamespace(user_id=BUYER if contact else BUYER+1,phone_number='+15550000001')
  if entry=='resume':await find_handler(c.router,'message','receive_customgw_phone_renewal')(msg,c.state)
  else:await find_handler(c.router,'callback_query','cb_pay_customgw_renewal')(FakeCallbackQuery(log,u,f'pay_customgw:{c.gid}',msg),c.state)
  return log.events
 return asyncio.run(run())

@pytest.mark.parametrize('entry',['direct','prompt','resume'])
@pytest.mark.parametrize('marker',['renewal','custom','config','order'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_composite_before_phone_invoice(checkout,monkeypatch,entry,marker,representation):
 c=checkout;setup(c,monkeypatch,entry,marker,'composite',representation);before=dump(c.db);st=state(c)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,entry)
 assert c.invoices==[] and c.events==[] and c.transitions==[] and c.effects==[] and c.calls==[]
 assert dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('entry',['direct','prompt','resume'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('target',['custom','config'])
def test_legacy_phone_exact_invoice_fsm(checkout,monkeypatch,entry,kind,target):
 c=checkout;setup(c,monkeypatch,entry,target,kind,'sqlite');c.renewal_kind=kind;before=dump(c.db);st=state(c);events=invoke(c,entry)
 if entry=='prompt':
  assert c.invoices==[] and c.transitions==['RenewalFlow:waiting_customgw_phone']
  assert state(c)==('RenewalFlow:waiting_customgw_phone',dict(st[1],customgw_gateway_id=c.gid))
  assert 'Synthetic Gateway' in events[-1].text and any(b.request_contact for row in events[-1].reply_markup.keyboard for b in row)
 else:
  assert c.invoices==[(True,('synthetic-main',BUYER,'synthetic','order',c.payment_order,2000),{'order_name':f'تمدید سرویس #{c.payment_order}','customer_phone':'+15550000001' if entry=='resume' else None})]
  assert events[-1].reply_markup.inline_keyboard[0][0].url=='https://pay.example.invalid/custom' and 'تمدید می‌شود' in events[-1].text
  assert state(c)==('RenewalFlow:waiting_receipt',st[1])
  assert c.transitions==(['RenewalFlow:waiting_receipt'] if entry=='resume' else [])
 assert dump(c.db)==before and c.effects==[] and c.calls==[]

@pytest.mark.parametrize('entry',['direct','prompt','resume'])
def test_unrelated_composite_phone_allowed(checkout,monkeypatch,entry):
 c=checkout;setup(c,monkeypatch,entry,'unrelated','composite');assert invoke(c,entry)

@pytest.mark.parametrize('entry',['direct','resume'])
@pytest.mark.parametrize('reason',['approved','disabled'])
def test_phone_unavailable_no_invoice(checkout,monkeypatch,entry,reason):
 c=checkout;setup(c,monkeypatch,entry)
 if reason=='approved':c.db.approve_renewal_order(c.payment_order)
 else:
  with c.db._get_conn() as conn:conn.execute('UPDATE custom_gateways SET enabled=0 WHERE id=?',(c.gid,));conn.commit()
 c.effects.clear();before=dump(c.db);st=state(c);events=invoke(c,entry)
 assert not c.invoices and len(events)==1 and dump(c.db)==before
 assert state(c)==((None,{}) if entry=='resume' else st)

def test_foreign_contact_only_prompt(checkout,monkeypatch):
 c=checkout;setup(c,monkeypatch,'resume');before=dump(c.db);st=state(c);events=invoke(c,'resume',False)
 assert not c.invoices and not c.transitions and state(c)==st and dump(c.db)==before
 assert len(events)==1 and 'شماره' in events[0].text
