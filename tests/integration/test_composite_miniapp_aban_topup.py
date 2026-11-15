"""T050hr/hs independent Aban wallet credit/delivery and fault/retry.
Synthetic paid verification handoff; real invoice/log/topup/wallet SQL.
No upstream payment authentication or HTTP tenant authority claim.
"""
import asyncio
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_miniapp_paid_stock_alerts import prepare as paid_prepare
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_legacy_guards import as_row

GATEWAY='abangateway'

def prepare(m,mp,representation='dict',marker='composite',scenario='success',outcome='verified_now'):
    paid_prepare(m,mp,representation,marker,'order')
    m.tid=m.db.create_topup(BUYER,1234)
    assert m.tid==m.oid # unrelated composite order shares numeric reference
    m.other_topup=m.db.create_topup(REF,555)
    create=getattr(m.db,'create_'+GATEWAY+'_invoice')
    m.iid=create('synthetic-topup','wallet_topup',m.tid,9999,7,70)
    m.sibling=create('synthetic-sibling','wallet_topup',m.other_topup,REF,555,5550)
    m.tenant=m.auth[2];m.tenant.db=m.db
    m.invoice=getattr(m.db,'get_'+GATEWAY+'_invoice')
    update=getattr(m.db,'update_'+GATEWAY+'_invoice_status')
    lookup='get_'+GATEWAY+'_invoice_by_invoice_id';old=getattr(m.db,lookup)
    mp.setattr(m.db,lookup,lambda iid,_old=old:as_row(dict(_old(iid)),representation))
    if scenario in ['approved','rejected','processing']:
        with m.db._get_conn() as c:c.execute('UPDATE wallet_topups SET status=? WHERE id=?',(scenario,m.tid))
    if scenario=='missing':
        with m.db._get_conn() as c:c.execute('DELETE FROM wallet_topups WHERE id=?',(m.tid,))
    m.events=[];m.args=[];m.fault=scenario
    async def verify(db,invoice):
        m.events.append('verify')
        if m.fault=='verify':raise RuntimeError('synthetic topup fault')
        if invoice['status']=='completed':return 'already_delivered'
        if outcome!='verified_now':return outcome
        update(invoice['invoice_id'],'completed');return 'verified_now'
    mp.setattr(getattr(m.server,GATEWAY+'_payment'),'try_verify_and_finalize',verify)
    for name in ['log_webhook_event','approve_topup','get_topup','add_wallet_credit']:
        old=getattr(m.db,name)
        def call(*a,_name=name,_old=old,**kw):
            m.events.append(_name);m.args.append((_name,a,kw))
            if m.fault==_name:raise RuntimeError('synthetic topup fault')
            return _old(*a,**kw)
        mp.setattr(m.db,name,call)
    class Session:
        async def __aenter__(self):
            m.events.append('session')
            if m.fault=='session':raise RuntimeError('synthetic topup fault')
            return self
        async def __aexit__(self,*a):return False
        async def post(self,url,json):
            m.events.append('notify');m.messages.append((url,json))
            if m.fault=='notify':raise RuntimeError('synthetic topup fault')
    mp.setattr(m.server.aiohttp,'ClientSession',Session)
    m.events.clear();m.args.clear();m.messages.clear()

def invoke(m):
    async def body():return {'invoice_id':'synthetic-topup'}
    request=SimpleNamespace(json=body,query_params={})
    m.error=None
    try:return asyncio.run(getattr(m.server,'api_'+GATEWAY+'_webhook')(request,m.tenant))
    except Exception as e:m.error=e;return None

def state(m):
    with m.db._get_conn() as c:return {t:[tuple(r) for r in c.execute('SELECT * FROM '+t+' ORDER BY 1')] for t in ['users','wallet_topups','orders','configs','products']}

def isolated(m):
    with m.db._get_conn() as c:return {t:[tuple(r) for r in c.execute('SELECT * FROM '+t+' ORDER BY 1')] for t in ['orders','configs','products']}

def check_logs(m,status):
    with m.db._get_conn() as c:rows=[dict(r) for r in c.execute('SELECT * FROM payment_webhook_logs ORDER BY id')]
    assert len(rows)==1 and rows[0]['gateway']==GATEWAY and rows[0]['txn_id']=='synthetic-topup'
    assert rows[0]['status']==status and rows[0]['verified']==int(status=='verified_now')

def repeat(m):
    before=state(m);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m)=={'status':'already_delivered'} and m.error is None
    assert m.events==['verify','log_webhook_event'] and state(m)==before and not m.messages

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('amount',[1,1234])
def test_topup_credit_invoice_message_isolation_repeat(mini,monkeypatch,representation,marker,amount):
    m=mini;prepare(m,monkeypatch,representation,marker)
    with m.db._get_conn() as c:c.execute('UPDATE wallet_topups SET amount=? WHERE id=?',(amount,m.tid))
    before=isolated(m)
    assert invoke(m)=={'status':'ok'} and m.error is None
    assert m.events==['verify','log_webhook_event','approve_topup','get_topup','add_wallet_credit','session','notify']
    assert ('approve_topup',(m.tid,),{}) in m.args and ('add_wallet_credit',(BUYER,amount),{}) in m.args
    assert m.db.get_wallet_credit(BUYER)==777+amount and m.db.get_wallet_credit(REF)==0
    assert m.db.get_topup(m.tid)['status']=='approved' and m.db.get_topup(m.other_topup)['status']=='pending'
    assert m.invoice(m.iid)['status']=='completed' and m.invoice(m.sibling)['status']=='new'
    assert isolated(m)==before and not m.delivery and not m.photos
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':9999,'text':'✅ پرداخت تایید شد و 7 تومان به کیف پول شما اضافه شد.'})]
    check_logs(m,'verified_now');repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['approved','rejected','processing','missing','verify','log_webhook_event','approve_topup','get_topup','add_wallet_credit','session','notify'])
def test_topup_fault_boundaries_and_fresh_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario=scenario);before=isolated(m)
    result=invoke(m)
    faults=['verify','log_webhook_event','approve_topup','get_topup','add_wallet_credit']
    assert result==(None if scenario in faults else {'status':'ok'})
    if scenario in faults:assert isinstance(m.error,RuntimeError) and str(m.error)=='synthetic topup fault'
    else:assert m.error is None
    seq=['verify','log_webhook_event','approve_topup','get_topup']
    if scenario not in ['approved','rejected','processing','missing']:seq+=['add_wallet_credit']
    if scenario in faults:seq=seq[:seq.index(scenario)+1]
    else:seq+=['session']+([] if scenario=='session' else ['notify'])
    assert m.events==seq
    assert m.invoice(m.iid)['status']==('new' if scenario=='verify' else 'completed')
    assert m.db.get_wallet_credit(BUYER)==(2011 if scenario in ['session','notify'] else 777)
    with m.db._get_conn() as c:row=c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()
    expected=scenario if scenario in ['approved','rejected','processing'] else 'approved' if scenario in ['add_wallet_credit','session','notify'] else 'pending'
    assert (row[0] if row else None)==(None if scenario=='missing' else expected)
    m.fault=None
    assert isolated(m)==before and m.invoice(m.sibling)['status']=='new' and m.db.get_topup(m.other_topup)['status']=='pending'
    assert len(m.messages)==int(scenario not in faults and scenario!='session')
    if scenario=='verify':
        m.fault=None;m.events.clear();assert invoke(m)=={'status':'ok'} and m.db.get_wallet_credit(BUYER)==2011
    else:repeat(m) # completed invoice prevents retry, including approval/credit loss

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('outcome',['already_delivered','not_paid_yet','expired','cancelled','error:synthetic','unknown'])
def test_nonverified_handoff_never_credits(mini,monkeypatch,representation,outcome):
    m=mini;prepare(m,monkeypatch,representation,outcome=outcome);before=state(m)
    for _ in range(2):
        m.events.clear();assert invoke(m)=={'status':outcome} and m.error is None
        assert m.events==['verify','log_webhook_event'] and state(m)==before and not m.messages
