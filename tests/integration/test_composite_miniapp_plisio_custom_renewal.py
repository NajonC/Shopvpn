"""T050gv/gw: independent signed Plisio custom renewal, real engine/SQL/history."""
import pytest
import database
import panel_providers
from panel_providers import PanelError
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_plisio_inline_stock import prepare as stock_prepare,invoke,logs
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_miniapp_plisio_pool_renewal import Clock,RENEWED
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

LINK='https://subscription.example.invalid/plisio-renewal'

def prepare(m,mp,representation='dict',kind=None,marker='order',mode='full',expired=False,scenario='success'):
    stock_prepare(m,mp,representation,kind,marker)
    mp.setattr(database,'datetime',Clock)
    m.sid=m.db.add_panel_server('Synthetic','3xui','https://panel.example.invalid','synthetic-user','synthetic-pass')
    m.target=m.db.add_custom_config(BUYER,m.sid,'plisio_renew',10,30,LINK,expires_at='2020-01-01T00:00:00' if expired else '2030-01-01T00:00:00')
    m.sibling_target=m.db.add_custom_config(BUYER,m.sid,'sibling',77,60,LINK,expires_at='2030-01-01T00:00:00')
    v,days={'full':(20,30),'volume':(5,0),'time':(0,10)}[mode]
    m.oid=m.db.create_renewal_order(BUYER,'custom',m.target,mode,v,days,180000)
    with m.db._get_conn() as c:c.execute('UPDATE crypto_invoices SET ref_id=? WHERE id=?',(m.oid,m.iid))
    old=m.db.get_custom_config_owned
    def owned(cid,uid,_old=old):
        row=_old(cid,uid)
        if row is None:return None
        row=dict(row)
        if cid==m.target and marker=='target' and kind is not None:row['service_kind']=kind
        if cid==m.sibling_target:row['service_kind']='composite'
        return as_row(row,representation)
    mp.setattr(m.db,'get_custom_config_owned',owned)
    m.args=[];m.remote=[]
    for name in ['apply_custom_config_renewal','add_custom_config_history','approve_renewal_order','list_admins']:
        old=getattr(m.db,name)
        def call(*a,_name=name,_old=old,**kw):
            m.events.append(_name);m.args.append((_name,a,kw))
            if m.fault==_name:raise RuntimeError('synthetic inline fault')
            return _old(*a,**kw)
        mp.setattr(m.db,name,call)
    class Provider:
        def __init__(self,server):
            m.events.append('factory');assert server['id']==m.sid
            if m.fault=='factory':raise PanelError('synthetic panel fault')
        async def update_user(self,username,**kw):
            m.events.append('update');m.args.append(('update',(username,),kw))
            if m.fault in {'update','unexpected'}:raise (PanelError if m.fault=='update' else RuntimeError)('synthetic panel fault')
            m.remote.append(('update',username,kw))
        async def get_user_usage(self,username):
            m.events.append('usage');assert username=='plisio_renew'
            if m.fault=='usage':raise PanelError('synthetic panel fault')
            return {'data_limit_bytes':26*1024**3}
    mp.setitem(panel_providers.PROVIDERS,'3xui',Provider)
    if scenario in {'foreign','release_order_claim','admin_first','admin_all'}:
        with m.db._get_conn() as c:c.execute('UPDATE custom_configs SET user_id=9001 WHERE id=?',(m.target,))
    if scenario=='missing':
        with m.db._get_conn() as c:c.execute('DELETE FROM custom_configs WHERE id=?',(m.target,))
    if scenario=='inactive':
        with m.db._get_conn() as c:c.execute('UPDATE panel_servers SET is_active=0 WHERE id=?',(m.sid,))
    if scenario=='lost_claim':
        m.db.claim_order(m.oid);read=m.db.get_order
        def stale(oid):
            row=read(oid)
            if row is None:return None
            row=dict(row)
            if oid==m.oid:row['status']='pending'
            return as_row(row,representation)
        mp.setattr(m.db,'get_order',stale)
    if scenario=='prior':m.db.approve_renewal_order(m.oid)
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,json):
            m.messages.append((url,json))
            if m.fault=='admin_all' or m.fault=='admin_first' and json['chat_id']==9001 or m.fault=='notify' and json['chat_id']==BUYER:raise RuntimeError('synthetic transport fault')
    mp.setattr(m.server.aiohttp,'ClientSession',Session)
    m.events.clear();m.trace.clear();m.args.clear();m.fault=None

def state(m):
    with m.db._get_conn() as c:return {t:[tuple(row) for row in c.execute('SELECT * FROM '+t)] for t in ['orders','configs','users','products','custom_configs','custom_config_history','panel_servers']}

def target(m):
    row=m.db.get_custom_config_by_id(m.target)
    return dict(row) if row else None

def repeat(m):
    before=state(m);remote=list(m.remote);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m)=={'status':'already_completed'} and m.error is None and not m.background
    assert m.events==['log_webhook_event'] and state(m)==before and m.remote==remote and not m.messages
    assert not m.delivery and not m.photos and len(logs(m))==2

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','target'])
@pytest.mark.parametrize('prior',[False,True])
def test_composite_custom_before_log_and_remote(mini,monkeypatch,representation,marker,prior):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,scenario='prior' if prior else 'success');before=dump(m.db)
    for _ in range(2):
        invoke(m)
        assert not m.events and dump(m.db)==before and not m.remote and not m.messages,'missing T053 independent Plisio custom renewal admission'
        assert isinstance(m.error,HTTPException) and m.error.status_code==403 and 'composite' in m.error.detail.lower(),'missing T053 explicit custom renewal refusal'
        assert all(s not in m.error.detail for s in [LINK,'plisio_renew','synthetic-pass']) and not m.background

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('mode',['full','volume','time'])
@pytest.mark.parametrize('expired',[False,True])
def test_custom_effects_history_delivery_repeat(mini,monkeypatch,representation,kind,mode,expired):
    m=mini;prepare(m,monkeypatch,representation,kind,mode=mode,expired=expired);before=target(m);sibling=dict(m.db.get_custom_config_by_id(m.sibling_target))
    assert invoke(m)=={'status':'ok'} and m.error is None and not m.background
    assert m.events==['log_webhook_event','update_crypto_invoice_status','claim_order','factory','update',*(['usage'] if mode=='full' else []),'apply_custom_config_renewal','add_custom_config_history','approve_renewal_order']
    v,days={'full':(20,30),'volume':(5,0),'time':(0,10)}[mode]
    kw=dict(add_volume_gb=v,add_days=days,reset_usage=mode=='full',preserve_remaining=mode=='full')
    assert m.remote==[('update','plisio_renew',kw)]
    assert m.args[:2]==[('update',('plisio_renew',),kw),('apply_custom_config_renewal',(m.target,v,days),dict(full_reset=mode=='full',set_volume_gb=26 if mode=='full' else None))]
    expected=dict(before);expected['volume_gb']={'full':26,'volume':15,'time':10}[mode];expected['duration_days']=30+days
    expected['expires_at']=({30:'2026-12-08T12:00:00',10:'2026-11-18T12:00:00',0:'2020-01-01T00:00:00'} if expired else {30:'2030-01-31T00:00:00',10:'2030-01-11T00:00:00',0:'2030-01-01T00:00:00'})[days]
    assert target(m)==expected and dict(m.db.get_custom_config_by_id(m.sibling_target))==sibling
    assert [(r['event_type'],r['detail']) for r in m.db.get_custom_config_history(m.target)]==[('renewal',f'+{v} گیگ / +{days} روز'),('purchase','10 گیگ / 30 روز')]
    assert m.db.get_order(m.oid)['status']=='approved' and m.get_invoice(m.iid)['status']=='completed'
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==0 and m.db.get_user(BUYER)['referral_first_purchase_rewarded']==0
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':BUYER,'text':RENEWED})]
    repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['factory','update','usage','unexpected','apply_custom_config_renewal','add_custom_config_history','approve_renewal_order','notify','foreign','missing','inactive','lost_claim','prior','release_order_claim','list_admins','admin_first','admin_all'])
def test_custom_failure_persistence_and_fresh_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario='foreign' if scenario=='list_admins' else scenario);before=target(m);m.fault=scenario
    result=invoke(m);fatal=scenario in {'approve_renewal_order','release_order_claim','list_admins'}
    assert result==(None if fatal else {'status':'ok'})
    assert (type(m.error),str(m.error))==((RuntimeError,'synthetic inline fault') if fatal else (type(None),'None'))
    base=['log_webhook_event','update_crypto_invoice_status'];chain=base+['claim_order','factory','update','usage','apply_custom_config_renewal','add_custom_config_history','approve_renewal_order']
    failures={'factory':chain[:4],'update':chain[:5],'unexpected':chain[:5],'usage':chain[:6],'apply_custom_config_renewal':chain[:7],'add_custom_config_history':chain[:8],'foreign':chain[:3],'missing':chain[:3],'inactive':chain[:3],'release_order_claim':chain[:3],'list_admins':chain[:3],'admin_first':chain[:3],'admin_all':chain[:3]}
    expect=failures[scenario]+['release_order_claim']+([] if scenario=='release_order_claim' else ['list_admins']) if scenario in failures else base if scenario=='prior' else chain[:3] if scenario=='lost_claim' else chain
    assert m.events==expect
    changed=scenario in {'add_custom_config_history','approve_renewal_order','notify'}
    if changed:
        expected=dict(before);expected.update(volume_gb=26,duration_days=60,expires_at='2030-01-31T00:00:00');assert target(m)==expected
    else:assert target(m)==before
    history=m.db.get_custom_config_history(m.target)
    assert len(history)==(2 if scenario in {'approve_renewal_order','notify'} else 1)
    with m.db._get_conn() as c:status=c.execute('SELECT status FROM orders WHERE id=?',(m.oid,)).fetchone()[0]
    assert status==('approved' if scenario in {'notify','prior'} else 'processing' if scenario in {'approve_renewal_order','release_order_claim','lost_claim'} else 'pending')
    assert len(m.remote)==int(scenario in {'usage','apply_custom_config_renewal','add_custom_config_history','approve_renewal_order','notify'})
    if scenario in failures and not fatal:
        assert [p['chat_id'] for _,p in m.messages]==[9001,9002]
        assert all(f'#{m.oid}' in p['text'] and 'دستی' in p['text'] for _,p in m.messages)
        assert all(('غیرمنتظره' in p['text'])==(scenario in {'unexpected','apply_custom_config_renewal','add_custom_config_history'}) for _,p in m.messages)
    elif scenario=='notify':assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':BUYER,'text':RENEWED})]
    else:assert not m.messages
    assert m.get_invoice(m.iid)['status']=='completed' and m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==0
    repeat(m)
