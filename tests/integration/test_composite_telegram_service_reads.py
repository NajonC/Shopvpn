"""T050jz/ka: actual Telegram selectors and independent read/disclosure callers.
Synthetic metadata projections do not create composite children in legacy SQL.
"""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import handlers_user
from panel_providers.base import PanelUserResult
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, RecordingBot, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
BUYER=5101
ACTIONS={'view':'cb_my_orders_view','refresh':'cb_my_orders_refresh','inquiry':'cb_service_inquiry','links':'cb_my_orders_links','qr':'cb_service_qr','history':'cb_service_history'}
PREFIX={'view':'mo_v','refresh':'mo_refresh','inquiry':'svc_inquiry','links':'mo_links','qr':'svc_qr','history':'svc_hist'}
PAIRS=[(a,s) for a in ACTIONS for s in (['custom'] if a in ('inquiry','history') else ['custom','config','order']+(['pending'] if a in ('view','refresh') else []))]

@pytest.fixture
def services(tmp_path,monkeypatch):
 db=database.Database(str(tmp_path/'reads.db'));db.init_db(9001);db.add_or_update_user(BUYER,'buyer','Buyer')
 server=db.add_panel_server('Synthetic','3xui','https://panel.example.invalid','fake-user','fake-pass')
 custom=db.add_custom_config(BUYER,server,'alpha',7,11,'https://sub.example.invalid/custom')
 sibling=db.add_custom_config(BUYER,server,'beta',8,12,'https://sub.example.invalid/sibling')
 cat=db.add_category('Stock');pid=db.add_product(cat,'Stock',1000);db.add_configs(pid,['https://sub.example.invalid/stock'])
 with db._get_conn() as conn:cid=conn.execute('SELECT id FROM configs WHERE product_id=?',(pid,)).fetchone()['id']
 oid=db.create_order(BUYER,pid,1000);assert db.approve_order(oid,cid)
 pending=db.create_order(BUYER,pid,1000)
 db.add_custom_config_history(custom,'purchase','synthetic retained history')
 calls=[]
 class Provider:
  async def get_user(self,username):calls.append(('get',username));return PanelUserResult(username,'https://sub.example.invalid/custom')
  async def get_user_usage(self,username):calls.append(('usage',username));return {'status':'active'}
 def provider(row):calls.append(('provider',row['id']));return Provider()
 async def fetch(url):calls.append(('fetch',url));return {'ok':False}
 async def links(url):calls.append(('links',url));return ['vless://synthetic-link']
 def qr(url):calls.append(('qr',url));return b'synthetic-qr'
 monkeypatch.setattr(handlers_user,'get_provider',provider);monkeypatch.setattr(handlers_user,'fetch_sub_info',fetch);monkeypatch.setattr(handlers_user,'fetch_individual_links',links);monkeypatch.setattr(handlers_user,'build_qr_bytes',qr)
 original_history=db.get_custom_config_history
 def history(i):calls.append(('history',i));return original_history(i)
 monkeypatch.setattr(db,'get_custom_config_history',history)
 orig={n:getattr(db,n) for n in ['get_custom_configs_for_user','get_user_orders','get_order_configs','get_config_by_id']}
 def inject(source,kind,representation):
  def convert(row,category):
   if row is None:return None
   d=dict(row);d.pop('service_kind',None)
   match=(source=='pending' and category=='order' and d['id']==pending) or (source==category and ((category!='custom' or d['id']==custom) and (category!='order' or d['id']==oid))) or (source=='unrelated' and category=='custom' and d['id']==sibling)
   if match and kind is not None:d['service_kind']=kind
   return as_row(d,representation)
  for n,category in [('get_custom_configs_for_user','custom'),('get_user_orders','order'),('get_order_configs','config')]:
   monkeypatch.setattr(db,n,lambda *args,n=n,category=category:[convert(r,category) for r in orig[n](*args)])
  monkeypatch.setattr(db,'get_config_by_id',lambda *a:convert(orig['get_config_by_id'](*a),'config'))
 router=handlers_user.create_user_router(db)
 try:yield SimpleNamespace(db=db,server=server,custom=custom,sibling=sibling,cid=cid,oid=oid,pending=pending,events=[],inject=inject,calls=calls,router=router)
 finally:db.close()

def invoke(c,action,source='custom'):
 log=TelegramLog();c.events=log.events;u=FakeUser(BUYER);msg=FakeMessage(log,BUYER,from_user=u);bot=RecordingBot(log)
 if action=='hub':asyncio.run(find_handler(c.router,'message','my_orders')(msg));return log.events
 if action in ('account','back'):name='cb_account_orders' if action=='account' else 'cb_my_orders_back';data='acct:orders' if action=='account' else 'mo_back'
 else:name=ACTIONS[action];data=PREFIX[action]+':'+('x'+str(c.custom) if source=='custom' else ('o'+str(c.pending) if source=='pending' else 'c'+str(c.cid)))
 call=FakeCallbackQuery(log,u,data,msg)
 handler=find_handler(c.router,'callback_query',name);asyncio.run(handler(call,bot) if action=='qr' else handler(call));return log.events

def callbacks(events):
 return [b.callback_data for e in events if e.reply_markup for row in getattr(e.reply_markup,'inline_keyboard',[]) for b in row if b.callback_data]

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('action,source',PAIRS)
def test_composite_read_refuses_before_effects(services,representation,action,source):
 c=services;c.inject(source,'composite',representation);before=dump(c.db)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,action,source)
 assert c.events==[],'composite read published before refusal'
 assert c.calls==[],'composite read crossed remote/disclosure/history boundary'
 assert dump(c.db)==before

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('source',['custom','config','order','pending'])
@pytest.mark.parametrize('action',['account','back'])
def test_composite_list_filters_only_selected(services,representation,source,action):
 c=services;c.inject(source,'composite',representation);before=dump(c.db);events=invoke(c,action);cb=callbacks(events)
 selected='x'+str(c.custom) if source=='custom' else ('o'+str(c.pending) if source=='pending' else 'c'+str(c.cid))
 assert 'mo_v:'+selected not in cb,'composite selector published legacy action'
 assert 'mo_v:x'+str(c.sibling) in cb
 assert c.calls==[] and dump(c.db)==before

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('action,source',PAIRS)
def test_legacy_read_exact_boundary(services,representation,kind,action,source):
 c=services;c.inject(source,kind,representation);before=dump(c.db);events=invoke(c,action,source)
 url='https://sub.example.invalid/'+('custom' if source=='custom' else 'stock')
 if action in ('view','refresh') and source=='pending':
  assert c.calls==[] and 'Stock' in str(events) and callbacks(events)==['mo_back']
 elif action in ('view','refresh'):
  expected=([('provider',c.server),('get','alpha')] if source=='custom' else [])+[('fetch',url)]
  assert c.calls==expected
  assert url in next(e.text for e in events if e.kind=='edit_text')
  assert 'mo_del:'+('x'+str(c.custom) if source=='custom' else ('o'+str(c.pending) if source=='pending' else 'c'+str(c.cid))) in callbacks(events)
 elif action=='inquiry':assert c.calls==[('provider',c.server),('usage','alpha'),('fetch',url)] and 'alpha' in str(events)
 elif action=='links':assert c.calls==[('links',url)] and 'vless://synthetic-link' in str(events)
 elif action=='qr':assert c.calls==[('qr',url)] and any(e.kind=='send_photo' and e.chat_id==BUYER for e in events)
 else:assert c.calls==[('history',c.custom)] and 'synthetic retained history' in str(events)
 assert dump(c.db)==before

@pytest.mark.parametrize('action',['account','back','hub','view','refresh','inquiry','links','qr','history'])
def test_unrelated_composite_allows_selected_legacy(services,action):
 c=services;c.inject('unrelated','composite','sqlite');events=invoke(c,action)
 assert events
 if action in ('account','back'):assert 'mo_v:x'+str(c.custom) in callbacks(events) and 'mo_v:x'+str(c.sibling) not in callbacks(events)
 if action=='hub':assert c.calls==[] and 'acct:orders' in callbacks(events)
