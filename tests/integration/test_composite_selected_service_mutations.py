"""R35/R36 real signed owned settings/removal bind typed custom product alone."""
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN,_call,mini
from tests.integration.test_composite_selected_service_reads import USER,URL,OTHER,seed,dump,auth_delta
from panel_providers.base import PanelError
NEW_URL='https://sub.example.invalid/SECRET-ROTATED'
LABEL='renamed_service'
OPS=('toggle','rename','auto-renew','delete','cut-access')

def state(db,key):
    with db._get_conn() as c:
        row=c.execute('SELECT * FROM custom_configs WHERE id=?',(key,)).fetchone()
        history=[tuple(r) for r in c.execute('SELECT event_type,detail FROM custom_config_history WHERE custom_config_id=? ORDER BY id',(key,))]
    return (dict(row) if row else None,history)

CASES=[(op,m) for op in OPS for m in ('composite','legacy','absent','unrelated','null_product','collision','parent')]+[(op,'remote_error') for op in ('toggle','rename','delete','cut-access')]+[('toggle','toggle_on'),('auto-renew','auto_off')]
@pytest.mark.parametrize('operation,mode',CASES,ids=[f'{op}-{m}' for op,m in CASES])
def test_selected_mutations(mini,monkeypatch,caplog,operation,mode):
    s=seed(mini,monkeypatch,'history',mode);db=s.db
    sid2=db.add_panel_server('Sibling server','3xui','https://sibling-panel.example.invalid','synthetic-user','synthetic-pass')
    if not s.siblings:
        cp2=db.create_custom_config_product('Unrelated custom',sid2,flat_price_per_gb=1000)
        s.siblings.append(db.add_custom_config(USER,sid2,'sibling_user',7,40,OTHER,product_id=cp2))
    foreign=db.add_custom_config(5102,sid2,'foreign_user',9,45,'https://sub.example.invalid/foreign')
    if mode=='toggle_on':db.set_custom_config_enabled(s.cc,USER,False)
    if mode=='auto_off':db.set_custom_config_auto_renew(s.cc,USER,True)
    s.before=dump(db);before=state(db,s.cc);siblings={key:state(db,key) for key in [*s.siblings,foreign]}
    events=s.events;server=dict(db.get_panel_server(s.sid));expected_enabled=mode=='toggle_on';auto_enabled=mode!='auto_off'
    class Provider:
        async def effect(self,name,*args):
            events.append((name,args,state(db,s.cc),dump(db)))
            if mode=='remote_error':raise PanelError('synthetic remote failure')
        async def set_enabled(self,*args):await self.effect('remote_toggle',*args)
        async def rename_user(self,*args):await self.effect('remote_rename',*args)
        async def delete_user(self,*args):await self.effect('remote_delete',*args)
        async def revoke_credentials(self,*args):
            await self.effect('remote_cut',*args);return SimpleNamespace(subscription_url=NEW_URL)
    def provider(selected_server):
        events.append(('factory',dict(selected_server),state(db,s.cc),dump(db)));return Provider()
    monkeypatch.setattr(mini.server,'get_provider',provider)
    for name in ('set_custom_config_enabled','rename_custom_config','set_custom_config_auto_renew','delete_owned_custom_config','update_custom_config_subscription_url','add_custom_config_history'):
        original=getattr(db,name)
        def observe(*args,_name=name,_original=original,**kw):
            events.append((_name,args,state(db,s.cc),dump(db)));return _original(*args,**kw)
        monkeypatch.setattr(db,name,observe)
    method='DELETE' if operation=='delete' else 'POST';url=f'/api/custom-configs/{s.cc}'+('' if operation=='delete' else '/'+operation)
    kwargs={'json':{'new_name':LABEL}} if operation=='rename' else {'json':{'enabled':auto_enabled}} if operation=='auto-renew' else {}
    code,result=_call(mini.server,method,url,token=MAIN_TOKEN,tg_id=USER,**kwargs)
    assert events[0]==('auth',MAIN_TOKEN,USER),'actual valid signed mutation ownership admission'
    if mode=='composite':
        assert [x[0] for x in events]==['auth'] and dump(db)==s.before,'selected custom product mutation crossed auth/provider/SQL/history boundary'
        assert code==403 and 'composite' in result.get('detail','').lower(),'explicit selected custom mutation reason'
        assert 'SECRET-SELECTED' not in str(result)+caplog.text
        return
    expected_code=502 if operation in ('toggle','cut-access') and mode=='remote_error' else 200
    assert code==expected_code,'permitted selected mutation remains allowed'
    assert events[1]==('upsert',(USER,'u5101','U'),s.before),'one exact mutation upsert before effects'
    assert len([e for e in events if e[0]=='auth'])==len([e for e in events if e[0]=='upsert'])==1
    for key,value in siblings.items():assert state(db,key)==value,'unrelated sibling owner/history/URL unchanged'
    after_auth=auth_delta(s.before);tail=events[2:]
    if operation in ('toggle','cut-access') and mode=='remote_error':
        assert code==502 and 'synthetic remote failure' in result['detail'],'original provider-error response bounds'
        assert dump(db)==after_auth and state(db,s.cc)==before,'failed provider preserves local state/history'
    else:assert code==200 and result['status']=='ok','permitted selected mutation remains allowed'
    if operation!='auto-renew':
        remote={'toggle':'remote_toggle','rename':'remote_rename','delete':'remote_delete','cut-access':'remote_cut'}[operation]
        args=('selected_user',expected_enabled) if operation=='toggle' else ('selected_user',LABEL) if operation=='rename' else ('selected_user',)
        assert tail[0]==('factory',server,before,after_auth),'exact selected provider/server before local write'
        assert tail[1]==(remote,args,before,after_auth),'exact selected provider username/state/name before persistence'
        local=tail[2:]
    else:local=tail
    row,history=state(db,s.cc);oldrow,oldhist=before
    if operation in ('toggle','cut-access') and mode=='remote_error':assert local==[],'no local history/persistence on provider error';return
    if operation=='delete':
        assert [e[0] for e in local]==['delete_owned_custom_config'],'original remote then actual local deletion order'
        assert local[0]==('delete_owned_custom_config',(s.cc,USER),before,after_auth),'exact selected owned deletion after remote'
        assert row is None and history==oldhist and result=={'status':'ok'},'selected deletion retains original history and response'
        if mode=='parent':
            with db._get_conn() as c:assert c.execute('SELECT user_deleted FROM orders WHERE id=?',(oldrow['order_id'],)).fetchone()[0]==1
        return
    newrow=dict(oldrow)
    if operation=='toggle':
        persist='set_custom_config_enabled';args=(s.cc,USER,expected_enabled);newrow['enabled']=int(expected_enabled);event='toggle';detail='فعال شد' if expected_enabled else 'غیرفعال شد';expected={'status':'ok','enabled':expected_enabled}
    elif operation=='rename':
        persist='rename_custom_config';args=(s.cc,USER,LABEL,None if mode=='remote_error' else LABEL);newrow['display_name']=LABEL
        if mode!='remote_error':newrow['username']=LABEL
        note='فقط نام نمایشی داخل بات تغییر کرد؛ لینک/کانفیگ فعلی روی پنل بدون تغییر کار می‌کند.' if mode=='remote_error' else 'روی خودِ پنل هم اعمال شد.'
        event='rename';detail=f'selected_user ← {LABEL} ({note})';expected={'status':'ok','display_name':LABEL,'note':note}
    elif operation=='auto-renew':
        persist='set_custom_config_auto_renew';args=(s.cc,USER,auto_enabled);newrow['auto_renew']=int(auto_enabled);event='auto_renew_toggle';detail='فعال شد' if auto_enabled else 'غیرفعال شد';expected={'status':'ok','auto_renew':auto_enabled}
    else:
        persist='update_custom_config_subscription_url';args=(s.cc,NEW_URL);newrow['subscription_url']=NEW_URL;event='cut_access';detail='دسترسی قطع و لینک جدید صادر شد';expected={'status':'ok','subscription_url':NEW_URL}
    assert [e[0] for e in local]==[persist,'add_custom_config_history'],'selected persistence precedes selected history'
    assert local[0]==(persist,args,before,after_auth),'exact selected local user/ID/value after provider'
    assert local[1][1:3]==((s.cc,event,detail),(newrow,oldhist)),'history sees selected persisted state and exact event/detail'
    assert row==newrow and history==oldhist+[(event,detail)] and result==expected,'exact selected local final state/history/response'
