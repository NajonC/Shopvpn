"""T050kf: actual amount/plan callers through the wallet/order helper.
The renewal engine is a recorded boundary with T050a/T018 downstream evidence.
"""
import asyncio
import pytest
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,find_handler,make_state
import handlers_user

CASES=[('amount','custom','volume'),('amount','custom','time'),('amount','config','time'),('pick','custom','full'),('pick','custom','volume'),('pick','custom','time'),('pick','config','time')]

@pytest.fixture
def checkout(services,monkeypatch):
 c=services;c.effects=[];c.engine_error=False;c.state=make_state(BUYER)
 category=c.db.add_category('Renew');c.product=c.db.add_product(category,'Renewal plan',3000,is_auto_provision=True,auto_provision_volume_gb=17,provision_server_id=c.server)
 c.db.set_setting('card_to_card_enabled','1');c.db.set_setting('card_to_card_auto_enabled','1')
 async def engine(db,row):
  assert db is c.db;c.effects.append(('engine',dict(row)))
  if c.engine_error:raise handlers_user.RenewalError('synthetic renewal failure')
  return 'synthetic renewal completed'
 monkeypatch.setattr(handlers_user,'execute_renewal',engine)
 for name in ['add_wallet_credit','create_renewal_order','approve_renewal_order','reject_order']:
  original=getattr(c.db,name)
  def observed(*args,name=name,original=original):c.effects.append((name,*args));return original(*args)
  monkeypatch.setattr(c.db,name,observed)
 original_product=c.db.get_product;original_custom=c.db.get_custom_config_by_id;original_order=c.db.get_order
 c.product_kind=None;c.stored_kind=None;c.renewal_kind=None
 def project(row,kind,representation='dict'):
  if row is None:return None
  d=dict(row);d.pop('service_kind',None)
  if kind is not None:d['service_kind']=kind
  return as_row(d,representation)
 monkeypatch.setattr(c.db,'get_product',lambda id:project(original_product(id),c.product_kind if id==c.product else None,c.representation))
 monkeypatch.setattr(c.db,'get_custom_config_by_id',lambda id:project(original_custom(id),c.stored_kind if id==c.sibling else None,c.representation))
 monkeypatch.setattr(c.db,'get_order',lambda id:project(original_order(id),c.renewal_kind if getattr(c,'payment_order',None)==id else None,c.representation))
 c.representation='dict'
 return c

def prepare(c,source='custom',kind=None,representation='dict',wallet=1000):
 c.representation=representation;c.inject(source,kind,representation);c.db.add_wallet_credit(BUYER,wallet);c.effects.clear()

def invoke(c,entry='pick',source='custom',mode='full',stored_sibling=False,stored_config=False):
 async def run():
  cb=('x'+str(c.custom)) if source=='custom' else 'c'+str(c.cid)
  target=c.custom if source=='custom' else c.cid
  if stored_sibling:target=c.sibling
  if stored_config:target=c.cid
  await c.state.set_state(handlers_user.RenewalFlow.waiting_amount)
  await c.state.set_data(dict(sentinel='retain',renew_mode=mode,renew_cb_id=cb,renew_target_kind='config' if stored_config else ('custom' if source=='custom' else 'config'),renew_target_id=target,renew_rate=1000))
  c.before_state=(await c.state.get_state(),await c.state.get_data())
  log=TelegramLog();c.events=log.events;user=FakeUser(BUYER);message=FakeMessage(log,BUYER,from_user=user,text='3')
  if entry=='amount':await find_handler(c.router,'message','receive_renewal_amount')(message,c.state)
  else:
   call=FakeCallbackQuery(log,user,'svc_renew_pick:'+mode+':'+cb+':'+str(c.product),message)
   await find_handler(c.router,'callback_query','cb_service_renew_pick')(call,c.state)
  return log.events
 return asyncio.run(run())

def assert_refusal(c,before,**kwargs):
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,**kwargs)
 assert c.effects==[] and c.calls==[] and c.events==[] and dump(c.db)==before
 assert (asyncio.run(c.state.get_state()),asyncio.run(c.state.get_data()))==c.before_state

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('wallet',[1000,5000])
@pytest.mark.parametrize('entry,source,mode',[('amount','custom','time'),('amount','config','time'),('amount','order','time'),('pick','custom','full'),('pick','config','time'),('pick','order','time')])
def test_composite_target_before_wallet_order(checkout,representation,wallet,entry,source,mode):
 c=checkout;prepare(c,source,'composite',representation,wallet);assert_refusal(c,dump(c.db),entry=entry,source=source,mode=mode)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('wallet',[1000,5000])
def test_composite_selected_product_before_wallet(checkout,representation,wallet):
 c=checkout;prepare(c,representation=representation,wallet=wallet);c.product_kind='composite';assert_refusal(c,dump(c.db))

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('wallet',[1000,5000])
def test_composite_stored_amount_target_before_wallet(checkout,representation,wallet):
 c=checkout;prepare(c,representation=representation,wallet=wallet);c.stored_kind='composite';assert_refusal(c,dump(c.db),entry='amount',mode='time',stored_sibling=True)

@pytest.mark.parametrize('entry,source,mode',CASES)
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('wallet',[1000,5000])
def test_legacy_checkout_exact_wallet_order_state(checkout,entry,source,mode,kind,wallet):
 c=checkout;prepare(c,source,kind,'sqlite',wallet);c.product_kind=kind;events=invoke(c,entry,source,mode)
 used=min(wallet,3000);target=c.custom if source=='custom' else c.cid
 expected_volume=(3 if entry=='amount' else 17) if mode in ('volume','full') else 0
 expected_days=(3 if entry=='amount' else 30) if mode in ('time','full') else 0
 assert c.effects[0]==('add_wallet_credit',BUYER,-used)
 assert c.effects[1]==('create_renewal_order',BUYER,source,target,mode,expected_volume,expected_days,3000,used)
 orders=[r for r in c.db.get_user_orders(BUYER) if r['is_renewal']];assert len(orders)==1;row=dict(orders[0])
 assert (row['renewal_target_kind'],row['renewal_target_id'],row['renewal_mode'],row['renewal_add_volume_gb'],row['renewal_add_days'],row['base_price'],row['wallet_used'],row['final_price'])==(source,target,mode,expected_volume,expected_days,3000,used,3000-used)
 assert c.db.get_wallet_credit(BUYER)==wallet-used
 assert c.db.get_custom_config_by_id(c.sibling)['volume_gb']==8
 if wallet>=3000:
  assert [x[0] for x in c.effects]==['add_wallet_credit','create_renewal_order','engine','approve_renewal_order']
  assert c.effects[2][1]['id']==row['id'] and c.effects[2][1]['status']=='pending' and row['status']=='approved'
  assert 'synthetic renewal completed' in str(events)
  assert (asyncio.run(c.state.get_state()),asyncio.run(c.state.get_data()))==c.before_state
 else:
  assert [x[0] for x in c.effects]==['add_wallet_credit','create_renewal_order'] and row['status']=='pending'
  assert asyncio.run(c.state.get_state())==handlers_user.RenewalFlow.waiting_receipt.state
  assert asyncio.run(c.state.get_data())=={**c.before_state[1],'order_id':row['id'],'renew_cb_id':c.before_state[1]['renew_cb_id']}
  assert '2,000' in str(events)

@pytest.mark.parametrize('entry',['amount','pick'])
def test_unrelated_composite_allows_checkout(checkout,entry):
 c=checkout;prepare(c,'unrelated','composite');invoke(c,entry,mode='time');assert c.db.get_wallet_credit(BUYER)==0 and any(x[0]=='create_renewal_order' for x in c.effects)

@pytest.mark.parametrize('entry',['amount','pick'])
def test_engine_failure_refunds_actual_wallet(checkout,entry):
 c=checkout;prepare(c,wallet=5000);c.engine_error=True;invoke(c,entry,mode='time')
 assert c.db.get_wallet_credit(BUYER)==5000
 rows=[r for r in c.db.get_user_orders(BUYER) if r['is_renewal']];assert len(rows)==1 and rows[0]['status']=='rejected'
 assert not any(x[0]=='approve_renewal_order' for x in c.effects)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('wallet',[1000,5000])
def test_composite_stored_config_target_before_wallet(checkout,representation,wallet):
 c=checkout;prepare(c,'config','composite',representation,wallet);assert_refusal(c,dump(c.db),entry='amount',mode='time',stored_config=True)

@pytest.mark.parametrize('target_kind',['custom','config'])
def test_legacy_stored_target_difference_preserved(checkout,target_kind):
 c=checkout;prepare(c);invoke(c,'amount',mode='time',stored_sibling=target_kind=='custom',stored_config=target_kind=='config')
 target=c.sibling if target_kind=='custom' else c.cid
 assert c.effects[1]==('create_renewal_order',BUYER,target_kind,target,'time',0,3,3000,1000)
 row=next(r for r in c.db.get_user_orders(BUYER) if r['is_renewal'])
 assert (row['renewal_target_kind'],row['renewal_target_id'],row['status'])==(target_kind,target,'pending')
 assert c.db.get_wallet_credit(BUYER)==0
