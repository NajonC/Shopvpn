"""T050kb/kc: actual delete and credential-revocation callers, owner-written."""
import asyncio
import pytest
from panel_providers.base import PanelUserResult, PanelError
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.integration.test_composite_telegram_service_reads import services, callbacks, BUYER
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, find_handler
ACTIONS={'delete_ask':('cb_my_orders_delete_ask','mo_del'),'delete_confirm':('cb_my_orders_delete_confirm','mo_delok'),'cut_ask':('cb_service_cut_ask','svc_cut'),'cut_confirm':('cb_service_cut_confirm','svc_cutok')}
PAIRS=[(a,s) for a in ACTIONS for s in (['custom','config','order'] if a.startswith('delete') else ['custom'])]
NEW='https://sub.example.invalid/replaced'

@pytest.fixture
def destruction(services,monkeypatch):
 c=services;c.effects=[];c.remote_error=False
 assigned=c.db.take_unused_configs(c.db.get_config_by_id(c.cid)["product_id"],BUYER,1)
 assert assigned and assigned[0]["id"]==c.cid
 class Provider:
  async def delete_user(self,username):
   c.effects.append(('delete_remote',username))
   if c.remote_error:raise PanelError('synthetic remote failure')
  async def revoke_credentials(self,username):
   c.effects.append(('revoke',username))
   if c.remote_error:raise PanelError('synthetic remote failure')
   return PanelUserResult(username,NEW)
  async def get_user(self,username):
   c.effects.append(('get',username));return PanelUserResult(username,NEW)
 def provider(row):c.effects.append(('provider',row['id']));return Provider()
 monkeypatch.setattr(handlers_user,'get_provider',provider)
 for name in ['delete_owned_config','delete_owned_custom_config','update_custom_config_subscription_url','add_custom_config_history']:
  original=getattr(c.db,name)
  def observed(*args,name=name,original=original):c.effects.append((name,*args));return original(*args)
  monkeypatch.setattr(c.db,name,observed)
 return c

def invoke(c,action,source='custom',user=BUYER):
 log=TelegramLog();c.events=log.events;u=FakeUser(user);message=FakeMessage(log,user,from_user=u)
 name,prefix=ACTIONS[action];cbid=('x'+str(c.custom) if source=='custom' else 'c'+str(c.cid));call=FakeCallbackQuery(log,u,prefix+':'+cbid,message)
 asyncio.run(find_handler(c.router,'callback_query',name)(call));return log.events

def snapshot(db):
 with db._get_conn() as conn:
  return {r[0]:[dict(x) for x in conn.execute('SELECT * FROM "'+r[0]+'"')] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")}

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('action,source',PAIRS)
def test_composite_destruction_refused_before_effects(destruction,representation,action,source):
 c=destruction;c.inject(source,'composite',representation);before=dump(c.db)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,action,source)
 assert c.effects==[] and c.calls==[],'composite destructive effect before refusal'
 assert c.events==[],'composite confirmation/publication before refusal'
 assert dump(c.db)==before

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('action,source',PAIRS)
def test_legacy_destruction_exact(destruction,representation,kind,action,source):
 c=destruction;c.inject(source,kind,representation);before=snapshot(c.db);events=invoke(c,action,source);after=snapshot(c.db)
 cbid='x'+str(c.custom) if source=='custom' else 'c'+str(c.cid)
 if action.endswith('ask'):
  confirm=('mo_delok:' if action.startswith('delete') else 'svc_cutok:')+cbid
  assert confirm in callbacks(events) and [e.kind for e in events]==['callback_answer','edit_text']
  assert events[-1].parse_mode=='Markdown' and 'غیرقابل بازگشت' in events[-1].text
  assert c.effects==[] and c.calls==[] and after==before
 elif action=='delete_confirm':
  expected={k:[dict(r) for r in rows] for k,rows in before.items()}
  if source=='custom':
   expected['custom_configs']=[r for r in expected['custom_configs'] if r['id']!=c.custom]
   assert c.effects==[('provider',c.server),('delete_remote','alpha'),('delete_owned_custom_config',c.custom,BUYER)]
  else:
   expected['configs']=[r for r in expected['configs'] if r['id']!=c.cid]
   for row in expected['orders']:
    if row['id']==c.oid:row['user_deleted']=1
   assert c.effects==[('delete_owned_config',c.cid,BUYER)]
  assert after==expected and c.calls==[]
  assert events[0].text=='✅ کانفیگ برای همیشه حذف شد.' and events[0].show_alert
  assert 'mo_v:'+cbid not in callbacks(events) and 'mo_v:x'+str(c.sibling) in callbacks(events)
 else:
  assert c.effects==[('provider',c.server),('revoke','alpha'),('update_custom_config_subscription_url',c.custom,NEW),('add_custom_config_history',c.custom,'cut_access','دسترسی قطع و لینک جدید صادر شد'),('provider',c.server),('get','alpha')]
  assert c.calls==[('fetch',NEW)]
  target=next(r for r in before['custom_configs'] if r['id']==c.custom)
  changed=next(r for r in after['custom_configs'] if r['id']==c.custom)
  assert changed==target|{'subscription_url':NEW}
  assert [r for r in after['custom_configs'] if r['id']!=c.custom]==[r for r in before['custom_configs'] if r['id']!=c.custom]
  old=before['custom_config_history'];new=after['custom_config_history'];assert new[:-1]==old and len(new)==len(old)+1
  assert new[-1]['custom_config_id']==c.custom and new[-1]['event_type']=='cut_access' and new[-1]['detail']=='دسترسی قطع و لینک جدید صادر شد'
  assert {k:v for k,v in after.items() if k not in ['custom_configs','custom_config_history','sqlite_sequence']}=={k:v for k,v in before.items() if k not in ['custom_configs','custom_config_history','sqlite_sequence']}
  assert NEW in str(events) and 'svc_cut:x'+str(c.custom) in callbacks(events)

@pytest.mark.parametrize('action',['delete_ask','delete_confirm','cut_ask','cut_confirm'])
def test_unrelated_composite_allows_destructive_legacy(destruction,action):
 c=destruction;c.inject('unrelated','composite','sqlite');before=dict(c.db.get_custom_config_owned(c.sibling,BUYER));events=invoke(c,action)
 assert events and dict(c.db.get_custom_config_owned(c.sibling,BUYER))==before
 if action.endswith('ask'):assert ('mo_delok:' if action=='delete_ask' else 'svc_cutok:')+'x'+str(c.custom) in callbacks(events)
 elif action=='delete_confirm':assert c.db.get_custom_config_owned(c.custom,BUYER) is None
 else:assert c.db.get_custom_config_owned(c.custom,BUYER)['subscription_url']==NEW

@pytest.mark.parametrize('action',['delete_confirm','cut_confirm'])
def test_remote_failure_preserves_legacy_ordering(destruction,action):
 c=destruction;c.remote_error=True;c.inject('custom','legacy','sqlite');before=snapshot(c.db);events=invoke(c,action)
 if action=='delete_confirm':
  assert c.effects==[('provider',c.server),('delete_remote','alpha'),('delete_owned_custom_config',c.custom,BUYER)]
  assert c.db.get_custom_config_owned(c.custom,BUYER) is None
  expected={**before,'custom_configs':[r for r in before['custom_configs'] if r['id']!=c.custom]};assert snapshot(c.db)==expected
  assert events[0].text=='✅ کانفیگ برای همیشه حذف شد.'
 else:
  assert c.effects==[('provider',c.server),('revoke','alpha')] and c.calls==[] and snapshot(c.db)==before
  assert 'synthetic remote failure' in str(events) and not any(x.startswith('svc_cutok:') for x in callbacks(events))

@pytest.mark.parametrize('action',['delete_ask','cut_ask','cut_confirm'])
def test_disabled_feature_stops_before_effects(destruction,action):
 c=destruction;c.db.set_setting('svc_show_delete' if action=='delete_ask' else 'svc_show_cut_access','0');before=dump(c.db);events=invoke(c,action)
 assert c.effects==[] and c.calls==[] and dump(c.db)==before and len(events)==1 and events[0].text=='این قابلیت غیرفعال است.'

@pytest.mark.parametrize('action',['delete_ask','delete_confirm','cut_ask','cut_confirm'])
def test_foreign_composite_refusal_is_opaque(destruction,action):
 c=destruction;c.db.add_or_update_user(5102,'other','Other');c.inject('custom','composite','sqlite');before=dump(c.db);events=invoke(c,action,user=5102)
 assert c.effects==[] and c.calls==[] and dump(c.db)==before
 assert events and 'composite' not in str(events).lower() and 'alpha' not in str(events)
 assert not any(x.startswith(('mo_delok:','svc_cutok:')) for x in callbacks(events))
