"""T050kq: independent admin bank/inventory HTTP deletion; real SQL effects.
Markers are synthetic projections, never composite child rows in legacy storage.
"""
import asyncio
from types import SimpleNamespace
import httpx
import pytest
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_web import load_admin_panel,session_cookie

@pytest.fixture
def webbank(services,monkeypatch,tmp_path):
 c=services;c.web=load_admin_panel(tmp_path);monkeypatch.setattr(c.web.MAIN_TENANT,'db',c.db)
 assert c.db.create_web_admin('owner','synthetic-hash',role='owner')==1
 with c.db._get_conn() as conn:conn.execute('UPDATE configs SET is_used=1,assigned_user_id=?,order_id=? WHERE id=?',(BUYER,c.oid,c.cid))
 c.effects=[]
 for n in ['admin_delete_bank_config','delete_config','log_admin_action']:
  f=getattr(c.db,n)
  def observe(*a,_n=n,_f=f,**kw):c.effects.append((_n,*a));return _f(*a,**kw)
  monkeypatch.setattr(c.db,n,observe)
 c.db.add_configs(c.db.get_order(c.oid)['product_id'],['https://sub.example.invalid/unused'])
 with c.db._get_conn() as conn:c.unused=conn.execute('SELECT id FROM configs WHERE is_used=0').fetchone()['id']
 c.project={n:getattr(c.db,n) for n in ['get_config_by_id','get_product','get_order','get_custom_config_by_id']}
 def inject(source,kind,representation,route):
  selected=c.cid if route=='bank' else c.unused
  for n,category in [('get_config_by_id','config'),('get_product','product'),('get_order','order'),('get_custom_config_by_id','unrelated')]:
   def get(i,_n=n,_category=category):
    row=c.project[_n](i)
    if row is None:return None
    d=dict(row);d.pop('service_kind',None)
    match=source==_category and (_category!='config' or i==selected)
    if match and kind is not None:d['service_kind']=kind
    return as_row(d,representation)
   monkeypatch.setattr(c.db,n,get)
 c.mark=inject
 return c

def request(c,route):
 async def call():
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.web.app,raise_app_exceptions=False),base_url='http://panel.test') as client:
   return await client.delete(('/api/user-configs/'+str(c.cid)) if route=='bank' else '/api/configs/'+str(c.unused),headers={'Cookie':'panel_session='+session_cookie(c.web.ADMIN_PANEL_SECRET,1,'owner','owner')})
 return asyncio.run(call())

PAIRS=[('bank',s) for s in ['config','product','order']]+[('inventory',s) for s in ['config','product']]
@pytest.mark.parametrize('route,source',PAIRS)
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_admin_bank_delete(webbank,route,source,kind,representation):
 c=webbank;c.mark(source,kind,representation,route);before=dump(c.db);sibling=dict(c.db.get_custom_config_by_id(c.custom));r=request(c,route)
 if kind=='composite':
  assert r.status_code==403 and 'composite' in r.json()['detail'].lower()
  assert c.effects==[] and dump(c.db)==before
 else:
  assert r.status_code==200 and r.json()==({'status':'ok'} if route=='bank' else {'ok':True})
  target=c.cid if route=='bank' else c.unused
  assert c.project['get_config_by_id'](target) is None
  assert c.effects[0]==(('admin_delete_bank_config' if route=='bank' else 'delete_config'),target)
  assert c.effects[1]==(('log_admin_action',1,'config_delete_admin',f'کانفیگ #{target} کاربر {BUYER} حذف شد (پنل وب - owner)','user',BUYER) if route=='bank' else ('log_admin_action',1,'config_delete',str(target),'config',target))
  order=c.project['get_order'](c.oid);assert order['user_deleted']==(1 if route=='bank' else 0)
  assert dict(c.db.get_custom_config_by_id(c.custom))==sibling

@pytest.mark.parametrize('route',['bank','inventory'])
def test_admin_bank_numeric_namespace(webbank,route):
 c=webbank;c.mark('unrelated','composite','sqlite',route)
 # custom ID and used config ID coincide; a custom-service marker must not ban bank storage.
 assert c.custom==c.cid
 assert request(c,route).status_code==200 and len(c.effects)==2
