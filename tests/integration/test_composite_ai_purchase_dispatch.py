"""T050kl: actual AI dispatch residual purchase/card paths; STOCK reused."""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_buy_start import shop, stock_product, BUYER, REFERRER, rows
from tests._harness.legacy_bot import FakeMessage,FakeUser,RecordingBot,TelegramLog,make_state,find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
import handlers_user

async def dispatch(c,mp,action,user=BUYER):
 async def reply(*args):return {'reply':'synthetic assistant reply','ui_action':action}
 mp.setattr(handlers_user.ai_support,'get_reply',reply)
 handler=find_handler(c.router,'message','ai_chat_receive')
 from tests.integration.test_composite_telegram_payment_policies import closure
 closure(handler,'_ai_last_call_at').clear()
 c.log=TelegramLog();c.message=FakeMessage(c.log,user,from_user=FakeUser(user),text='synthetic confirmed request')
 c.state=getattr(c,'state',make_state(user))
 await handler(c.message,c.state,RecordingBot(c.log))

def cards(c):
 return [b.callback_data for e in c.log.events if e.reply_markup for row in getattr(e.reply_markup,'inline_keyboard',[]) for b in row if b.callback_data]

@pytest.mark.parametrize('branch,action',[(b,a) for b in ['direct','auto'] for a in ['show_product','funded','insufficient','wallet_disabled']]+[('stock',a) for a in ['show_product','insufficient','wallet_disabled']])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_ai_purchase_dispatch(shop,monkeypatch,branch,action,kind,representation):
 c=shop;pid=stock_product(c,links=3) if branch=='stock' else c.db.add_product(c.category_id,branch,100000,is_auto_provision=True,auto_provision_volume_gb=50,provision_server_id=7 if branch=='direct' else None)
 other=c.db.add_product(c.category_id,'unrelated',1000)
 wallet=50000 if action=='insufficient' else 250000
 c.db.add_wallet_credit(BUYER,wallet);c.db.set_referred_by(BUYER,REFERRER);c.db.set_setting('referral_percent','10');c.db.set_setting('deliver_individual_configs_enabled','0')
 if action=='wallet_disabled':c.db.set_product_payment_methods(pid,['card_to_card'])
 original=c.db.get_product
 def get(id):
  row=original(id)
  if row is None:return None
  d=dict(row)
  if id==pid and kind is not None:d['service_kind']=kind
  if id==other:d['service_kind']='composite'
  return as_row(d,representation)
 monkeypatch.setattr(c.db,'get_product',get)
 c.trace=[];c.remote=[]
 for name in ['count_available_configs','get_product_payment_methods','get_wallet_credit','create_order','add_wallet_credit','approve_order_auto','reward_referrer_if_first_purchase']:
  f=getattr(c.db,name)
  def observed(*a,_n=name,_f=f,**kw):c.trace.append((_n,a,kw));return _f(*a,**kw)
  monkeypatch.setattr(c.db,name,observed)
 async def provision(db,product,quantity,user_id=None,order_id=None,_branch='direct'):
  c.remote.append((_branch,db is c.db,product['id'],quantity,user_id,order_id));return [{'subscription_url':f'https://sub.example.invalid/{_branch}-{i}'} for i in [1,2]]
 async def auto(*a,**kw):return await provision(*a,**kw,_branch='auto')
 monkeypatch.setattr(handlers_user,'provision_direct',provision);monkeypatch.setattr(handlers_user,'provision_auto_config',auto)
 before=dump(c.db);a={'type':'show_product' if action=='show_product' else 'finalize_wallet_purchase','product_id':pid,'quantity':2}
 if kind=='composite':
  with pytest.raises(ValueError,match='^composite_unsupported$'):asyncio.run(dispatch(c,monkeypatch,a))
  assert c.trace==[] and c.remote==[]
  # Conversation persistence is permitted before action admission.
  after=dump(c.db);assert [v for v in after if 'ai_' not in v]==[v for v in before if 'ai_' not in v]
  assert cards(c)==['ai_end'] and not any(e.kind=='send_photo' for e in c.log.events)
  assert [e.text for e in c.log.events if e.kind=='message_answer']==['در حال بررسی... ⏳','synthetic assistant reply']
  return
 asyncio.run(dispatch(c,monkeypatch,a))
 if action!='funded':
  assert rows(c,'SELECT COUNT(*) FROM orders')==[(0,)] and c.remote==[]
  assert original(pid)['id']==pid and c.db.get_wallet_credit(BUYER)==wallet
  assert any(x.startswith('buy_start:'+str(pid)+':') for x in cards(c))
  if action!='show_product':assert any(e.text and 'کافی نیست' in e.text for e in c.log.events)
 else:
  order=c.db.get_order(1)
  assert order is not None, 'funded valid AI purchase must create its order'
  assert (order['user_id'],order['product_id'],order['quantity'],order['base_price'],order['wallet_used'],order['final_price'],order['status'])==(BUYER,pid,2,200000,200000,0,'approved')
  assert c.db.get_wallet_credit(BUYER)==50000 and c.db.get_wallet_credit(REFERRER)==20000
  assert c.remote==[(branch,True,pid,2,BUYER,1)]
  effects=[n for n,a,k in c.trace if n in ['create_order','add_wallet_credit','approve_order_auto','reward_referrer_if_first_purchase']]
  assert effects==['create_order','add_wallet_credit','approve_order_auto','reward_referrer_if_first_purchase','add_wallet_credit']
  assert sum(e.kind=='send_photo' and e.chat_id==BUYER for e in c.log.events)==2
