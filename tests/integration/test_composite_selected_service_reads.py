"""R33/R34: actual signed HTTP reads bind bank rows or custom-product rows.

Only discriminator projections and external fetch IO are synthetic. Ownership,
expiry eligibility, SQL, signature validation, routes and auth persistence are real.
"""
from datetime import datetime, timedelta, timezone
import re
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _call, _shop, mini

USER=5101
URL='https://sub.example.invalid/SECRET-SELECTED'
OTHER='https://sub.example.invalid/sibling'
ENTRIES=('orders','sub_bank','sub_custom','customs','expiring','history')

def dump(db):
    with db._get_conn() as c:return list(c.iterdump())

def auth_delta(before):
    return [re.sub(r'(INSERT INTO "sqlite_sequence" VALUES\(\'users\',)([0-9]+)(\);)',lambda m:m[1]+str(int(m[2])+1)+m[3],s) for s in before]

def seed(mini,monkeypatch,entry,mode):
    db=mini.main
    for uid in (USER,5102):db.add_or_update_user(uid,f'u{uid}','U')
    sid=db.add_panel_server('Selected','3xui','https://panel.example.invalid','synthetic-user','synthetic-pass')
    pid=_shop(db,'Ordinary parent',12000,[URL,OTHER])
    cp=db.create_custom_config_product('Typed custom product',sid,flat_price_per_gb=1000)
    # Numeric collision is deliberate: these product namespaces are unrelated.
    assert cp==pid
    exp=(datetime.now(timezone.utc).replace(tzinfo=None)+timedelta(days=2)).isoformat()
    custom=entry not in ('orders','sub_bank')
    oid=cfg=cc=None
    if custom:
        parent=db.create_order(USER,pid,12000) if mode=='parent' else None
        cc=db.add_custom_config(USER,sid,'selected_user',10,30,URL,order_id=parent,expires_at=exp,product_id=None if mode=='null_product' else cp)
        db.add_custom_config_history(cc,'seed','selected history')
    else:
        oid=db.create_order(USER,pid,12000)
        taken=db.take_unused_configs(pid,USER,1);cfg=taken[0]['id']
        assert db.approve_order(oid,[cfg])
        with db._get_conn() as c:c.execute('UPDATE configs SET expires_at=? WHERE id=?',(exp,cfg))
    marked_bank=set();marked_cp=set();marked_ordinary=set()
    if mode in ('composite','mixed'):
        (marked_cp if custom else marked_bank).add(cp if custom else cfg)
    if mode=='collision':marked_ordinary.add(pid)
    siblings=[]
    if mode in ('unrelated','mixed'):
        # URL/history entries must tolerate an owned marked sibling. Aggregate
        # lists instead use foreign or ineligible rows outside their selection.
        owner=USER if entry in ('sub_bank','sub_custom','history','expiring') or mode=='mixed' else 5102
        cp2=db.create_custom_config_product('Sibling custom product',sid,flat_price_per_gb=1000)
        far=(datetime.now(timezone.utc).replace(tzinfo=None)+timedelta(days=40)).isoformat()
        sibling=db.add_custom_config(owner,sid,'sibling_user',7,40,OTHER,expires_at=exp if mode=='mixed' else far,product_id=cp2)
        siblings.append(sibling)
        if mode=='unrelated' and entry!='sub_bank':marked_cp.add(cp2)
        if entry=='sub_bank' and mode=='unrelated':
            other_order=db.create_order(USER,pid,12000);taken=db.take_unused_configs(pid,USER,1);assert db.approve_order(other_order,[taken[0]['id']]);marked_bank.add(taken[0]['id'])
        if entry=='orders' and mode=='mixed':
            sibling_order=db.create_order(USER,pid,12000);taken=db.take_unused_configs(pid,USER,1);assert db.approve_order(sibling_order,[taken[0]['id']])
        if entry=='expiring' and mode=='unrelated':
            # Native union must exclude active test and inactive due rows too.
            test=db.add_custom_config(USER,sid,'test_sibling',1,1,'https://sub.example.invalid/test',expires_at=exp,source='test',product_id=cp2)
            inactive=db.add_custom_config(USER,sid,'inactive_sibling',1,1,'https://sub.example.invalid/inactive',expires_at=exp,product_id=cp2)
            with db._get_conn() as c:c.execute("UPDATE custom_configs SET status='inactive' WHERE id=?",(inactive,))
    for name,marked in [('get_config_by_id',marked_bank),('get_order_configs',marked_bank),('get_custom_config_product',marked_cp),('get_product',marked_ordinary)]:
        original=getattr(db,name)
        def wrap(*args,_orig=original,_marked=marked,**kwargs):
            result=_orig(*args,**kwargs)
            def project(row):
                if row is None:return None
                data=dict(row);data.pop('service_kind',None)
                if data['id'] in _marked:data['service_kind']='composite'
                elif mode=='legacy':data['service_kind']='legacy'
                return data
            return [project(x) for x in result] if isinstance(result,list) else project(result)
        monkeypatch.setattr(db,name,wrap)
    events=[];before=dump(db)
    validate=mini.server.validate_init_data
    def verified(data,token):
        result=validate(data,token);events.append(('auth',token,result and result['user']['id']));return result
    monkeypatch.setattr(mini.server,'validate_init_data',verified)
    upsert=db.add_or_update_user
    def auth(*args,**kw):
        events.append(('upsert',args,dump(db)));return upsert(*args,**kw)
    monkeypatch.setattr(db,'add_or_update_user',auth)
    async def fetch(link):
        events.append(('fetch',link,dump(db)));return {'ok':False,'marker':link}
    monkeypatch.setattr(mini.server,'fetch_sub_info',fetch)
    history=db.get_custom_config_history
    def hist(key,*args,**kw):
        events.append(('history',key,dump(db)));return history(key,*args,**kw)
    monkeypatch.setattr(db,'get_custom_config_history',hist)
    url={'orders':'/api/orders','sub_bank':'/api/sub-info','sub_custom':'/api/sub-info','customs':'/api/custom-configs','expiring':'/api/expiring','history':f'/api/custom-configs/{cc}/history'}[entry]
    return SimpleNamespace(db=db,entry=entry,mode=mode,oid=oid,cfg=cfg,cc=cc,cp=cp,pid=pid,sid=sid,exp=exp,before=before,events=events,url=url,params={'link':URL} if entry.startswith('sub_') else {},siblings=siblings)

CASES=[(e,m) for e in ENTRIES for m in ('composite','legacy','absent','unrelated')]+[(e,m) for e in ('sub_custom','customs','expiring','history') for m in ('null_product','collision','parent')]+[(e,'mixed') for e in ('orders','customs','expiring')]
@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_reads(mini,monkeypatch,caplog,entry,mode):
    s=seed(mini,monkeypatch,entry,mode)
    # Assert native selected ownership and eligible projection, never a canned entry.
    if s.cc:
        row=s.db.get_custom_config_owned(s.cc,USER);assert row['user_id']==USER
        assert row['product_id']==(None if mode=='null_product' else s.cp)
        if entry=='expiring':
            actual=s.db.get_expiring_configs_for_user(USER);assert any(r['config_id']==s.cc and r['product_id'] is None and r['link']==URL for r in actual)
    else:assert s.db.get_config_by_id(s.cfg)['assigned_user_id']==USER
    code,result=_call(mini.server,'GET',s.url,token=MAIN_TOKEN,tg_id=USER,params=s.params)
    assert s.events[0]==('auth',MAIN_TOKEN,USER),'actual valid signed ownership admission'
    if mode in ('composite','mixed'):
        assert [e[0] for e in s.events]==['auth'] and dump(s.db)==s.before,'selected composite read crossed auth/history/fetch/export boundary'
        assert code==403 and 'composite' in result.get('detail','').lower(),'explicit selected composite read reason'
        assert 'SECRET-SELECTED' not in str(result)+caplog.text
        return
    assert code==200,'permitted selected read remains allowed'
    assert s.events[1]==('upsert',(USER,'u5101','U'),s.before),'one exact signed upsert before publication'
    assert len([e for e in s.events if e[0]=='auth'])==len([e for e in s.events if e[0]=='upsert'])==1
    after=auth_delta(s.before);assert after!=s.before and dump(s.db)==after,'only permitted auth sequence changes'
    if entry=='orders':
        assert len(result)==1
        assert result[0]=={'id':s.oid,'product_name':'Ordinary parent','quantity':1,'status':'approved','final_price':12000,'expires_at':s.exp,'link':URL,'links':[URL],'config_ids':[s.cfg],'is_disabled':False,'is_custom_config':False},'exact selected bank export'
    elif entry=='customs':
        row=s.db.get_custom_config_owned(s.cc,USER)
        assert result==[{'id':s.cc,'username':'selected_user','display_name':'selected_user','volume_gb':10,'duration_days':30,'subscription_url':URL,'created_at':row['created_at'],'expires_at':s.exp,'is_test':False,'enabled':True,'auto_renew':False}],'exact selected custom export'
    elif entry.startswith('sub_'):assert result=={'ok':False,'marker':URL},'exact requested owned URL result'
    elif entry=='expiring':assert result==[{'product_name':'🛠 کانفیگ شخصی «selected_user»','expires_at':s.exp,'link':URL}],'exact selected eligible custom expiry export'
    else:
        rows=s.db.get_custom_config_history(s.cc);s.events.pop() # discard oracle's own observation
        assert result==[{k:r[k] for k in ('event_type','detail','created_at')} for r in rows],'exact selected owned history'
    tail=s.events[2:]
    if entry.startswith('sub_') or entry=='expiring':assert tail==[('fetch',URL,after)],'fetch exactly selected URL once after admission'
    elif entry=='history':assert tail==[('history',s.cc,after)],'history exactly selected owned ID after admission'
    else:assert tail==[],'no fetch/history for list export'
