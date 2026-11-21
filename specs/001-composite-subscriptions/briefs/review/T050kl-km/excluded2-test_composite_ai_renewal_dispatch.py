"""T050km: independent AI continuation, actual renewal SQL, synthetic engine."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_renewal_checkout import checkout,prepare
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_ai_purchase_dispatch import dispatch
from tests.integration.test_composite_ai_catalog_legacy import dump

CASES=[('custom','full'),('custom','volume'),('custom','time'),('config','time'),('order','time')]
@pytest.mark.parametrize('source,mode',CASES)
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('wallet',[1000,5000])
def test_ai_renewal_dispatch(checkout,monkeypatch,source,mode,kind,representation,wallet):
 c=checkout;prepare(c,source,kind,representation,wallet)
 if mode=='full':c.product_kind=kind
 c.db.set_setting('renewal_price_per_gb','1000');c.db.set_setting('renewal_price_per_day','1000')
 before=dump(c.db)
 action=dict(type='finalize_wallet_renewal',service_id=('x'+str(c.custom)) if source=='custom' else 'c'+str(c.cid),mode=mode,amount=3,product_id=c.product)
 if kind=='composite':
  with pytest.raises(ValueError,match='^composite_unsupported$'):asyncio.run(dispatch(c,monkeypatch,action,user=BUYER))
  assert c.effects==[] and c.calls==[]
  assert [e.text for e in c.log.events if e.kind=='message_answer']==['در حال بررسی... ⏳','synthetic assistant reply']
  assert [v for v in dump(c.db) if 'ai_' not in v]==[v for v in before if 'ai_' not in v]
  assert asyncio.run(c.state.get_data())=={} and asyncio.run(c.state.get_state()) is None
  return
 asyncio.run(dispatch(c,monkeypatch,action,user=BUYER))
 orders=[r for r in c.db.get_user_orders(BUYER) if r['is_renewal']]
 if wallet<3000:
  assert orders==[] and c.effects==[] and c.db.get_wallet_credit(BUYER)==wallet
  assert any(e.text and 'کافی نیست' in e.text for e in c.log.events)
 else:
  assert len(orders)==1;r=orders[0];target=c.custom if source=='custom' else c.cid;k='custom' if source=='custom' else 'config'
  volume=17 if mode=='full' else 3 if mode=='volume' else 0;days=30 if mode=='full' else 3 if mode=='time' else 0
  assert (r['renewal_target_kind'],r['renewal_target_id'],r['renewal_mode'],r['renewal_add_volume_gb'],r['renewal_add_days'],r['base_price'],r['wallet_used'],r['final_price'],r['status'])==(k,target,mode,volume,days,3000,3000,0,'approved')
  assert c.effects[0]==('add_wallet_credit',BUYER,-3000)
  assert c.effects[1]==('create_renewal_order',BUYER,k,target,mode,volume,days,3000,3000)
  assert [x[0] for x in c.effects]==['add_wallet_credit','create_renewal_order','engine','approve_renewal_order']
  assert c.db.get_wallet_credit(BUYER)==2000 and 'synthetic renewal completed' in str(c.log.events)
 assert asyncio.run(c.state.get_data())=={} and asyncio.run(c.state.get_state()) is None

@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_ai_renewal_product_independent_admission(checkout,monkeypatch,representation):
 c=checkout;prepare(c,representation=representation,wallet=5000);c.product_kind='composite'
 with pytest.raises(ValueError,match='^composite_unsupported$'):asyncio.run(dispatch(c,monkeypatch,dict(type='finalize_wallet_renewal',service_id='x'+str(c.custom),mode='full',product_id=c.product),user=BUYER))
 assert c.effects==[] and c.calls==[]

@pytest.mark.parametrize('mode',['full','time'])
def test_ai_renewal_unrelated_composite(checkout,monkeypatch,mode):
 c=checkout;prepare(c,'unrelated','composite',wallet=5000);c.db.set_setting('renewal_price_per_day','1000')
 asyncio.run(dispatch(c,monkeypatch,dict(type='finalize_wallet_renewal',service_id='x'+str(c.custom),mode=mode,amount=3,product_id=c.product),user=BUYER))
 assert c.db.get_wallet_credit(BUYER)==2000 and c.effects[-1][0]=='approve_renewal_order'
