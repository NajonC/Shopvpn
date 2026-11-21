"""T050kn: actual AI mutation continuations with real flags/history/refresh."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_ai_purchase_dispatch import dispatch
from tests.integration.test_composite_ai_catalog_legacy import dump
import handlers_user
from panel_providers.base import PanelError,PanelUserResult

ACTIONS=[('toggle_auto_renew',False),('toggle_auto_renew',True),('toggle_service_enabled',False),('toggle_service_enabled',True),('rename_service',True)]
GENERIC=['در حال بررسی... ⏳','synthetic assistant reply']
@pytest.fixture
def mutations(services,monkeypatch):
 c=services;c.effects=[];c.remote_error=False
 class Provider:
  async def set_enabled(self,name,value):
   c.effects.append(('remote_enabled',name,value))
   if c.remote_error:raise PanelError('synthetic refusal')
  async def rename_user(self,old,new):
   c.effects.append(('remote_rename',old,new))
   if c.remote_error:raise PanelError('synthetic refusal')
  async def get_user(self,name):c.effects.append(('read',name));return PanelUserResult(name,'https://sub.example.invalid/custom')
 def provider(row):c.effects.append(('provider',row['id']));return Provider()
 monkeypatch.setattr(handlers_user,'get_provider',provider)
 for name in ['set_custom_config_auto_renew','set_custom_config_enabled','rename_custom_config','add_custom_config_history']:
  f=getattr(c.db,name)
  def observe(*args,_n=name,_f=f,**kw):c.effects.append((_n,*args));return _f(*args,**kw)
  monkeypatch.setattr(c.db,name,observe)
 c.db.set_setting('custom_config_prefix','shop')
 return c

def invoke(c,mp,action,value=True):
 return asyncio.run(dispatch(c,mp,dict(type=action,service_id='x'+str(c.custom),enabled=value,new_name='new_name'),user=BUYER))

def assert_generic_only(c):
 assert [e.text for e in c.log.events if e.kind=='message_answer']==GENERIC
 assert not any(e.kind in ('edit_text','send_photo','send_message') for e in c.log.events)

@pytest.mark.parametrize('action,value',ACTIONS)
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_ai_mutation_dispatch(mutations,monkeypatch,action,value,representation,kind):
 c=mutations;c.inject('custom',kind,representation);before=dict(c.db.get_custom_config_by_id(c.custom));sibling=dict(c.db.get_custom_config_by_id(c.sibling));history=[dict(r) for r in c.db.get_custom_config_history(c.custom)];c.calls.clear()
 if kind=='composite':
  snapshot=dump(c.db)
  with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,monkeypatch,action,value)
  assert c.effects==[] and c.calls==[];assert_generic_only(c)
  assert [v for v in dump(c.db) if 'ai_' not in v]==[v for v in snapshot if 'ai_' not in v]
  return
 invoke(c,monkeypatch,action,value)
 row=dict(c.db.get_custom_config_by_id(c.custom));expected=dict(before)
 if action=='toggle_auto_renew':
  expected['auto_renew']=int(value);event='auto_renew_toggle';detail='فعال شد' if value else 'غیرفعال شد'
  assert c.effects[:2]==[('set_custom_config_auto_renew',c.custom,BUYER,value),('add_custom_config_history',c.custom,event,detail)]
 elif action=='toggle_service_enabled':
  expected['enabled']=int(value);event='toggle';detail='فعال شد' if value else 'غیرفعال شد'
  assert c.effects[:4]==[('provider',c.server),('remote_enabled','alpha',value),('set_custom_config_enabled',c.custom,BUYER,value),('add_custom_config_history',c.custom,event,detail)]
 else:
  expected.update(username='new_name',display_name='new_name');event='rename';detail='alpha ← new_name (روی خودِ پنل هم اعمال شد)'
  assert c.effects[:4]==[('provider',c.server),('remote_rename','alpha','new_name'),('rename_custom_config',c.custom,BUYER,'new_name','new_name'),('add_custom_config_history',c.custom,event,detail)]
 assert row==expected and row['user_id']==BUYER and dict(c.db.get_custom_config_by_id(c.sibling))==sibling
 current=[dict(r) for r in c.db.get_custom_config_history(c.custom)];assert len(current)==len(history)+1 and current[1:]==history
 assert (current[0]['custom_config_id'],current[0]['event_type'],current[0]['detail'])==(c.custom,event,detail)
 assert c.effects[-2:]==[('provider',c.server),('read',expected['username'])]
 assert c.calls==[('fetch','https://sub.example.invalid/custom'),('history',c.custom)]
 assert any(e.kind=='edit_text' and 'https://sub.example.invalid/custom' in (e.text or '') for e in c.log.events)

@pytest.mark.parametrize('action',['toggle_auto_renew','toggle_service_enabled','rename_service'])
def test_ai_mutation_unrelated_composite(mutations,monkeypatch,action):
 c=mutations;c.inject('unrelated','composite','sqlite');invoke(c,monkeypatch,action)
 assert any(e[0]=='add_custom_config_history' for e in c.effects)

@pytest.mark.parametrize('action',['toggle_service_enabled','rename_service'])
def test_ai_mutation_remote_error_legacy_contract(mutations,monkeypatch,action):
 c=mutations;c.remote_error=True;c.inject('custom',None,'dict');before=dict(c.db.get_custom_config_by_id(c.custom));invoke(c,monkeypatch,action,False)
 row=dict(c.db.get_custom_config_by_id(c.custom))
 if action=='toggle_service_enabled':assert row==before and c.effects==[('provider',c.server),('remote_enabled','alpha',False)]
 else:
  assert row==dict(before,display_name='new_name') and row['username']=='alpha'
  assert c.effects[:3]==[('provider',c.server),('remote_rename','alpha','new_name'),('rename_custom_config',c.custom,BUYER,'new_name',None)]
  assert any('فقط نام نمایشی' in str(x) for x in c.effects if x[0]=='add_custom_config_history')
