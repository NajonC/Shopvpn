"""T050kr/ks: actual admin custom DELETE/transfer, real SQL and notification.
Synthetic projected discriminators never create composite children in legacy SQL.
"""
import asyncio
import httpx
import pytest
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_web import load_admin_panel,session_cookie,drain_tasks
TARGET=5202

@pytest.fixture
def webcustom(services,monkeypatch,tmp_path):
 c=services;c.web=load_admin_panel(tmp_path);monkeypatch.setattr(c.web.MAIN_TENANT,'db',c.db)
 assert c.db.create_web_admin('owner','synthetic-hash',role='owner')==1
 c.db.add_or_update_user(TARGET,'recipient','Recipient')
 cat=c.db.add_category('Direct');pid=c.db.add_product(cat,'Direct',3000,is_auto_provision=True,provision_server_id=c.server)
 c.linked=c.db.create_order(BUYER,pid,3000)
 with c.db._get_conn() as conn:conn.execute('UPDATE custom_configs SET order_id=? WHERE id=?',(c.linked,c.custom))
 c.effects=[];c.remote_error=False;c.server_missing=False
 c.original={n:getattr(c.db,n) for n in ['get_custom_config_by_id','get_order','get_product','get_panel_server']}
 class Provider:
  async def delete_user(self,name):
   c.effects.append(('remote_delete',name))
   if c.remote_error:raise RuntimeError('synthetic remote failure')
 def provider(row):c.effects.append(('provider',row['id']));return Provider()
 monkeypatch.setattr(c.web,'get_provider',provider)
 def server(i):return None if c.server_missing else c.original['get_panel_server'](i)
 monkeypatch.setattr(c.db,'get_panel_server',server)
 for n in ['delete_owned_custom_config','transfer_custom_config','add_custom_config_history','log_admin_action']:
  f=getattr(c.db,n)
  def observe(*a,_n=n,_f=f,**kw):c.effects.append((_n,*a));return _f(*a,**kw)
  monkeypatch.setattr(c.db,n,observe)
 async def send(token,chat,text,**kw):
  c.effects.append(('notification',chat,text))
  # Real notify_user schedules this external boundary after history/audit.
  row=c.original['get_custom_config_by_id'](c.custom)
  assert row is not None and row['user_id']==TARGET
  assert c.db.get_custom_config_history(c.custom)[0]['event_type']=='transfer'
  assert c.db.get_admin_logs()[0][0]['action']=='custom_config_transfer'
  return True
 monkeypatch.setattr(c.web,'tg_send',send)
 def mark(source,kind,representation):
  for n,category in [('get_custom_config_by_id','custom'),('get_order','order'),('get_product','product')]:
   def get(i,_n=n,_category=category):
    row=c.original[_n](i)
    if row is None:return None
    d=dict(row);d.pop('service_kind',None)
    match=source==_category and (_category!='custom' or i==c.custom)
    match=match or (source=='unrelated' and _category=='custom' and i==c.sibling)
    if match and kind is not None:d['service_kind']=kind
    return as_row(d,representation)
   monkeypatch.setattr(c.db,n,get)
 c.mark=mark
 return c

def request(c,action):
 async def call():
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.web.app,raise_app_exceptions=False),base_url='http://panel.test') as client:
   path='/api/custom-configs/'+str(c.custom)
   headers={'Cookie':'panel_session='+session_cookie(c.web.ADMIN_PANEL_SECRET,1,'owner','owner')}
   r=await client.delete(path,headers=headers) if action=='delete' else await client.post(path+'/transfer',headers=headers,json={'target_telegram_id':TARGET})
   await drain_tasks()
   return r
 return asyncio.run(call())

def assert_legacy(c,action,before,sibling,history):
 row=c.original['get_custom_config_by_id'](c.custom)
 if action=='delete':
  assert row is None,'legacy delete must remove the selected owned row'
  assert c.original['get_order'](c.linked)['user_deleted']==1
  lead=[] if c.server_missing else [('provider',c.server),('remote_delete','alpha')]
  audit=('log_admin_action',1,'custom_config_delete_admin',f'سرویس «alpha» کاربر {BUYER} حذف شد (پنل وب - owner)','user',BUYER)
  assert c.effects==lead+[('delete_owned_custom_config',c.custom,BUYER),audit]
 else:
  assert row is not None,'valid recipient transfer must retain the service'
  assert dict(row)==dict(before,user_id=TARGET)
  assert c.original['get_order'](c.linked)['user_deleted']==0
  detail=f'از {BUYER} به {TARGET} (پنل وب - owner)'
  audit=('log_admin_action',1,'custom_config_transfer',f'سرویس «alpha» از کاربر {BUYER} به {TARGET} منتقل شد (پنل وب)','user',BUYER)
  text='📦 یک کانفیگ («alpha») از طرف مدیریت به حساب شما منتقل شد.\nبرای مشاهده، حساب کاربری ← سرویس‌ها و سفارش‌های من را ببینید.'
  assert c.effects==[('transfer_custom_config',c.custom,BUYER,TARGET),('add_custom_config_history',c.custom,'transfer',detail),audit,('notification',TARGET,text)]
  current=[dict(x) for x in c.db.get_custom_config_history(c.custom)]
  assert len(current)==len(history)+1 and current[1:]==history
  assert (current[0]['custom_config_id'],current[0]['event_type'],current[0]['detail'])==(c.custom,'transfer',detail)
 assert dict(c.original['get_custom_config_by_id'](c.sibling))==sibling
 logs,total=c.db.get_admin_logs();assert len(logs)==1
 assert (logs[0]['admin_id'],logs[0]['action'],logs[0]['details'],logs[0]['record_type'],logs[0]['record_id'])==(*audit[1:5],str(audit[5]))

@pytest.mark.parametrize('action',['delete','transfer'])
@pytest.mark.parametrize('source',['custom','order','product'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_admin_custom_mutations(webcustom,action,source,kind,representation):
 c=webcustom;c.mark(source,kind,representation);snapshot=dump(c.db);before=dict(c.original['get_custom_config_by_id'](c.custom));sibling=dict(c.original['get_custom_config_by_id'](c.sibling));history=[dict(x) for x in c.db.get_custom_config_history(c.custom)]
 r=request(c,action)
 if kind=='composite':
  assert r.status_code==403 and 'composite' in r.json()['detail'].lower()
  assert c.effects==[] and dump(c.db)==snapshot
 else:
  assert r.status_code==200 and r.json()=={'status':'ok'}
  assert_legacy(c,action,before,sibling,history)

@pytest.mark.parametrize('action',['delete','transfer'])
def test_admin_custom_unrelated_composite(webcustom,action):
 c=webcustom;c.mark('unrelated','composite','sqlite')
 before=dict(c.original['get_custom_config_by_id'](c.custom));sibling=dict(c.original['get_custom_config_by_id'](c.sibling));history=[dict(x) for x in c.db.get_custom_config_history(c.custom)]
 assert request(c,action).status_code==200
 assert_legacy(c,action,before,sibling,history)

@pytest.mark.parametrize('boundary',['remote_error','server_missing'])
def test_admin_delete_best_effort(webcustom,boundary,caplog):
 c=webcustom;setattr(c,boundary,True);before=dict(c.original['get_custom_config_by_id'](c.custom));sibling=dict(c.original['get_custom_config_by_id'](c.sibling));history=[dict(x) for x in c.db.get_custom_config_history(c.custom)]
 assert request(c,'delete').status_code==200
 assert_legacy(c,'delete',before,sibling,history)
 if boundary=='remote_error':assert 'synthetic remote failure' in caplog.text
