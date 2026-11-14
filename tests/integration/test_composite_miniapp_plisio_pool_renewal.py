"""T050gt/gu: real Plisio inline pool renewal SQL and fresh retry boundaries."""
import pytest
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_plisio_inline_stock import prepare as stock_prepare, invoke, logs, business
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini, BUYER, REF, MAIN_TOKEN
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_gateway_pool_renewal_guards import Clock
import database

RENEWED='✅ سرویس شما با موفقیت تمدید شد.'

def prepare(m,mp,representation='dict',kind=None,marker='order',mode='time',expired=False,scenario='success'):
    stock_prepare(m,mp,representation,kind,marker)
    mp.setattr(database,'datetime',Clock)
    with m.db._get_conn() as c:
        m.target=c.execute('SELECT id FROM configs WHERE product_id=? ORDER BY id',(m.pid,)).fetchone()[0]
        c.execute('UPDATE configs SET is_used=1,assigned_user_id=?,expires_at=?,renewal_reminder_sent=1 WHERE id=?',(BUYER,'2020-01-01T00:00:00' if expired else '2030-01-01T00:00:00',m.target))
    v,days={'time':(0,10),'full':(20,30),'volume':(5,0)}[mode]
    m.oid=m.db.create_renewal_order(BUYER,'config',m.target,mode,v,days,180000)
    with m.db._get_conn() as c:c.execute('UPDATE crypto_invoices SET ref_id=? WHERE id=?',(m.oid,m.iid))
    old=m.db.get_config_by_id
    def config(cid,_old=old):
        row=_old(cid)
        if row is None:return None
        row=dict(row)
        if cid==m.target and marker=='target' and kind is not None:row['service_kind']=kind
        return as_row(row,representation)
    mp.setattr(m.db,'get_config_by_id',config)
    m.args=[]
    for name in ['extend_pool_config_expiry','approve_renewal_order']:
        old=getattr(m.db,name)
        def call(*a,_name=name,_old=old,**kw):
            m.events.append(_name);m.args.append((_name,a,kw))
            if m.fault==_name:raise RuntimeError('synthetic inline fault')
            return _old(*a,**kw)
        mp.setattr(m.db,name,call)
    if scenario=='foreign':
        with m.db._get_conn() as c:c.execute('UPDATE configs SET assigned_user_id=9001 WHERE id=?',(m.target,))
    if scenario=='missing':
        with m.db._get_conn() as c:c.execute('DELETE FROM configs WHERE id=?',(m.target,))
    if scenario=='lost_claim':
        m.db.claim_order(m.oid);read=m.db.get_order
        def stale(oid):
            r=read(oid)
            if r is None:return None
            r=dict(r)
            if oid==m.oid:r['status']='pending'
            return as_row(r,representation)
        mp.setattr(m.db,'get_order',stale)
    if scenario=='prior':m.db.approve_renewal_order(m.oid)
    m.events.clear();m.trace.clear();m.args.clear()

def rows(m):
    with m.db._get_conn() as c:return [dict(r) for r in c.execute('SELECT * FROM configs ORDER BY id')]

def repeat(m,state):
    m.events.clear();m.messages.clear()
    assert invoke(m)=={'status':'already_completed'} and m.error is None and not m.background
    assert m.events==['log_webhook_event'] and business(m)==state and not m.messages and not m.delivery and not m.photos
    assert len(logs(m))==2

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','target','product'])
@pytest.mark.parametrize('prior',[False,True])
def test_composite_pool_before_log_and_effects(mini,monkeypatch,representation,marker,prior):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,scenario='prior' if prior else 'success');before=dump(m.db)
    for _ in range(2):
        invoke(m)
        assert not m.events and dump(m.db)==before and not m.messages,'missing T053 independent Plisio pool renewal admission'
        assert isinstance(m.error,HTTPException) and m.error.status_code==403 and 'composite' in m.error.detail.lower(),'missing T053 explicit pool renewal refusal'
        assert not m.background and 'vless://' not in m.error.detail

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('mode',['time','volume','full'])
@pytest.mark.parametrize('expired',[False,True])
def test_pool_effects_and_repeat(mini,monkeypatch,representation,kind,mode,expired):
    m=mini;prepare(m,monkeypatch,representation,kind,mode=mode,expired=expired);before=rows(m)
    assert invoke(m)=={'status':'ok'} and m.error is None and not m.background
    assert m.events==['log_webhook_event','update_crypto_invoice_status','claim_order','extend_pool_config_expiry','approve_renewal_order']
    days={'time':10,'volume':0,'full':30}[mode]
    assert m.args==[('extend_pool_config_expiry',(m.target,BUYER,days),{}),('approve_renewal_order',(m.oid,),{})]
    expected=[dict(r) for r in before];expected[0]['expires_at']=({0:'2026-11-08T12:00:00',10:'2026-11-18T12:00:00',30:'2026-12-08T12:00:00'} if expired else {0:'2030-01-01T00:00:00',10:'2030-01-11T00:00:00',30:'2030-01-31T00:00:00'})[days]
    assert rows(m)==expected
    assert m.db.get_order(m.oid)['status']=='approved' and m.get_invoice(m.iid)['status']=='completed'
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==0 and m.db.get_user(BUYER)['referral_first_purchase_rewarded']==0
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':BUYER,'text':RENEWED})]
    assert not m.delivery and not m.photos
    repeat(m,business(m))

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['extend_pool_config_expiry','approve_renewal_order','notify','release_order_claim','foreign','missing','lost_claim','prior'])
def test_pool_fault_persistence_and_fresh_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario='foreign' if scenario=='release_order_claim' else scenario);before=rows(m);m.fault=scenario
    result=invoke(m)
    fatal=scenario in {'approve_renewal_order','release_order_claim'}
    assert result==(None if fatal else {'status':'ok'})
    assert (type(m.error),str(m.error))==((RuntimeError,'synthetic inline fault') if fatal else (type(None),'None'))
    base=['log_webhook_event','update_crypto_invoice_status']
    expected=base if scenario=='prior' else base+['claim_order'] if scenario=='lost_claim' else base+['claim_order','extend_pool_config_expiry']+(['release_order_claim'] if scenario in {'extend_pool_config_expiry','foreign','missing','release_order_claim'} else ['approve_renewal_order'])
    assert m.events==expected
    changed=scenario in {'approve_renewal_order','notify'}
    after=[dict(r) for r in before]
    if changed:after[0]['expires_at']='2030-01-11T00:00:00'
    assert rows(m)==after
    with m.db._get_conn() as c:status=c.execute('SELECT status FROM orders WHERE id=?',(m.oid,)).fetchone()[0]
    assert status==('approved' if scenario in {'notify','prior'} else 'processing' if scenario in {'approve_renewal_order','release_order_claim','lost_claim'} else 'pending')
    if scenario in {'extend_pool_config_expiry','foreign','missing'}:
        assert [p['chat_id'] for _,p in m.messages]==[9001,9002]
        assert all(f'#{m.oid}' in p['text'] and 'دستی' in p['text'] for _,p in m.messages)
        assert all(('غیرمنتظره' in p['text'])==(scenario=='extend_pool_config_expiry') for _,p in m.messages)
    elif scenario=='notify':assert len(m.messages)==1 and m.messages[0][1]=={'chat_id':BUYER,'text':RENEWED}
    else:assert not m.messages
    assert m.get_invoice(m.iid)['status']=='completed' and m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==0
    m.fault=None;repeat(m,business(m))
