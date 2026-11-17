"""T050kd/ke: independent service toggle and renewal entry admission."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_service_reads import services,BUYER,callbacks
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,find_handler,make_state
import handlers_user
from panel_providers.base import PanelUserResult,PanelError


def invoke(c,action,mode='full',source='custom',user=BUYER):
 log=TelegramLog();c.events=log.events;u=FakeUser(user);msg=FakeMessage(log,user,from_user=u)
 cb='x'+str(c.custom) if source=='custom' else 'c'+str(c.cid);call=FakeCallbackQuery(log,u,('svc_toggle:'+cb) if action=='toggle' else 'svc_renew:'+mode+':'+cb,msg)
 fn=find_handler(c.router,'callback_query','cb_service_toggle' if action=='toggle' else 'cb_service_renew_start')
 asyncio.run(fn(call) if action=='toggle' else fn(call,c.state))
 return log.events

@pytest.fixture
def entry(services,monkeypatch):
 c=services;c.state=make_state(BUYER);c.effects=[]
 c.db.set_setting('renewal_price_per_gb','100');c.db.set_setting('renewal_price_per_day','200')
 cat=c.db.add_category('Renew');p=c.db.add_product(cat,'Renew',3000)
 c.db.edit_product(p,is_auto_provision=1,provision_server_id=c.server,auto_provision_volume_gb=17,duration_days=30)
 c.product=p
 class Provider:
  async def get_user(self,user):c.effects.append(('read',user));return PanelUserResult(user,'https://sub.example.invalid/custom')
  async def set_enabled(self,user,value):
   c.effects.append(('remote',user,value))
   if getattr(c,'remote_error',False):raise PanelError('synthetic failure')
 def provider(row):c.effects.append(('provider',row['id']));return Provider()
 monkeypatch.setattr(handlers_user,'get_provider',provider)
 for n,label in [('set_custom_config_enabled','local'),('add_custom_config_history','history'),('get_all_products','products')]:
  original=getattr(c.db,n)
  def wrap(*a,original=original,label=label,**kw):c.effects.append((label,*a));return original(*a,**kw)
  monkeypatch.setattr(c.db,n,wrap)
 return c

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('action,mode',[('toggle','full'),('renew','full'),('renew','volume'),('renew','time')])
def test_composite_entry_before_any_effect(entry,representation,action,mode):
 c=entry;c.inject('custom','composite',representation);before=dump(c.db)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,action,mode)
 assert c.effects==[] and c.calls==[] and c.events==[]
 assert asyncio.run(c.state.get_data())=={} and asyncio.run(c.state.get_state()) is None
 assert dump(c.db)==before

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('enabled',[0,1])
def test_legacy_toggle_exact_effects(entry,representation,kind,enabled):
 c=entry;c.db.set_custom_config_enabled(c.custom,BUYER,bool(enabled));c.inject('custom',kind,representation);c.effects.clear();history_before=len(c.db.get_custom_config_history(c.custom));c.calls.clear()
 invoke(c,'toggle')
 assert c.effects[:4]==[('provider',c.server),('remote','alpha',not bool(enabled)),('local',c.custom,BUYER,not bool(enabled)),('history',c.custom,'toggle','فعال شد' if not enabled else 'غیرفعال شد')]
 assert c.db.get_custom_config_by_id(c.custom)['enabled']==1-enabled
 assert c.db.get_custom_config_by_id(c.sibling)['enabled']==1
 assert len(c.db.get_custom_config_history(c.custom))==history_before+1

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('mode',['full','volume','time'])
def test_legacy_renew_entry_exact_menu_or_state(entry,representation,kind,mode):
 c=entry;c.inject('custom',kind,representation);before=dump(c.db);events=invoke(c,'renew',mode)
 if mode=='full':
  assert c.effects==[('products',)] and asyncio.run(c.state.get_state()) is None
  callbacks=[b.callback_data for e in events if e.reply_markup for row in getattr(e.reply_markup,'inline_keyboard',[]) for b in row]
  assert 'svc_renew_pick:full:x'+str(c.custom)+':'+str(c.product) in callbacks
 else:
  assert c.effects==[]
  assert asyncio.run(c.state.get_data())==dict(renew_mode=mode,renew_cb_id='x'+str(c.custom),renew_target_kind='custom',renew_target_id=c.custom,renew_rate=100 if mode=='volume' else 200)
  assert asyncio.run(c.state.get_state())==handlers_user.RenewalFlow.waiting_amount.state
 assert dump(c.db)==before

@pytest.mark.parametrize('action,mode',[('toggle','full'),('renew','full'),('renew','volume'),('renew','time')])
def test_unrelated_composite_selected_legacy(entry,action,mode):
 c=entry;c.inject('unrelated','composite','sqlite');assert invoke(c,action,mode)
 if action=='toggle':assert ('remote','alpha',False) in c.effects
 elif mode=='full':assert c.effects==[('products',)]
 else:assert asyncio.run(c.state.get_data())['renew_target_id']==c.custom

@pytest.mark.parametrize('action,mode',[('toggle','full'),('renew','full'),('renew','volume'),('renew','time')])
@pytest.mark.parametrize('reason',['disabled','foreign'])
def test_entry_ineligible_no_effect(entry,monkeypatch,action,mode,reason):
 c=entry
 if reason=='disabled':c.db.set_setting('svc_show_toggle' if action=='toggle' else 'svc_show_renew_'+mode,'0')
 else:c.db.add_or_update_user(5102,'other','Other')
 before=dump(c.db);assert invoke(c,action,mode,user=5102 if reason=='foreign' else BUYER)
 assert c.effects==[] and c.calls==[] and dump(c.db)==before
 assert asyncio.run(c.state.get_data())=={} and asyncio.run(c.state.get_state()) is None

def test_toggle_remote_failure_preserves_local(entry):
 c=entry;c.remote_error=True;before=dump(c.db);invoke(c,'toggle')
 assert c.effects==[('provider',c.server),('remote','alpha',False)] and dump(c.db)==before

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('source',['config','order'])
def test_composite_pool_time_entry(entry,representation,source):
 c=entry;c.inject(source,'composite',representation);before=dump(c.db)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,'renew','time',source)
 assert c.effects==[] and c.calls==[] and c.events==[] and dump(c.db)==before
 assert asyncio.run(c.state.get_data())=={} and asyncio.run(c.state.get_state()) is None

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
def test_legacy_pool_time_entry(entry,representation,kind):
 c=entry;c.inject('config',kind,representation);before=dump(c.db);invoke(c,'renew','time','config')
 assert asyncio.run(c.state.get_data())==dict(renew_mode='time',renew_cb_id='c'+str(c.cid),renew_target_kind='config',renew_target_id=c.cid,renew_rate=200)
 assert asyncio.run(c.state.get_state())==handlers_user.RenewalFlow.waiting_amount.state
 assert c.effects==[] and dump(c.db)==before

@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_renew_full_menu_filters_composite_product(entry,monkeypatch,representation):
 c=entry;cat=c.db.add_category('Other');composite=c.db.add_product(cat,'Composite projection',4000,is_auto_provision=True,provision_server_id=c.server,auto_provision_volume_gb=23)
 other_server=c.db.add_panel_server('Other','3xui','https://other.example.invalid','fake-user','fake-pass')
 foreign=c.db.add_product(cat,'Other panel',5000,is_auto_provision=True,provision_server_id=other_server,auto_provision_volume_gb=29)
 original=c.db.get_all_products
 def products():
  rows=[]
  for row in original():
   d=dict(row)
   if row['id']==composite:d['service_kind']='composite'
   rows.append(as_row(d,representation))
  return rows
 monkeypatch.setattr(c.db,'get_all_products',products);before=dump(c.db);events=invoke(c,'renew')
 assert callbacks(events)==['svc_renew_pick:full:x'+str(c.custom)+':'+str(c.product),'mo_v:x'+str(c.custom)]
 assert asyncio.run(c.state.get_data())=={} and dump(c.db)==before
