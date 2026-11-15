"""T050ip/iq actual manual admin approval/credit/log/notification; synthetic transport.
Direct route invocation supplies resolved admin, without claiming HTTP authority.
"""
import asyncio
import pytest
from fastapi import HTTPException
from tests._harness.legacy_web import load_admin_panel
from tests.integration.test_composite_direct_topup import prepare as direct_prepare,status
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF
from tests.integration.test_composite_miniapp_plisio_topup import isolated
ADMIN={'id':9001,'username':'synthetic-owner'}

def prepare(m,mp,tmp_path,representation='dict',marker='composite',scenario='success'):
    direct_prepare(m,mp,representation,marker,scenario)
    m.web=load_admin_panel(tmp_path);mp.setattr(m.web,'db',m.db)
    m.admin_messages=[];m.admin_args=[]
    old=m.db.log_admin_action
    def log(*args):
        m.events.append('log_admin_action');m.admin_args.append(args)
        if m.fault=='log_admin_action':raise RuntimeError('synthetic admin fault')
        return old(*args)
    mp.setattr(m.db,'log_admin_action',log)
    async def send(token,chat,text):
        m.events.append('send');m.admin_messages.append((token,chat,text))
    def token():
        m.events.append('token')
        if m.fault=='token':raise RuntimeError('synthetic admin fault')
        return 'synthetic-admin-token'
    mp.setattr(m.web,'_bot_token',token);mp.setattr(m.web,'tg_send',send)
    m.events.clear();m.args.clear();m.sql_events.clear()

def invoke(m):
    async def run():
        try:return await m.web.api_approve_topup(m.tid,admin=ADMIN)
        finally:await asyncio.sleep(0) # drain actual notify_user's scheduled synthetic send
    m.error=None
    try:return asyncio.run(run())
    except Exception as e:m.error=e;return None

def logs(m):
    with m.raw_conn() as c:return [tuple(r) for r in c.execute('SELECT admin_id,action,details,record_type,record_id FROM admin_logs ORDER BY id')]

def assert_isolated(m,before):
    assert isolated(m)==before and not m.messages and not m.delivery and not m.photos
    assert m.db.get_wallet_credit(REF)==0 and m.db.get_wallet_credit(9999)==0
    with m.raw_conn() as c:
        assert c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.other_topup,)).fetchone()[0]=='pending'
        assert [r[0] for r in c.execute('SELECT status FROM crypto_invoices ORDER BY id')]==['new','new']
        assert c.execute('SELECT count(*) FROM payment_webhook_logs').fetchone()[0]==0

def expected_log(m):return (9001,'topup_approve',f'شارژ #{m.tid} تایید شد (پنل وب - synthetic-owner)','topup',str(m.tid))

def repeat(m):
    m.fault=None;m.events.clear();m.admin_messages.clear();before=logs(m);wallet=m.db.get_wallet_credit(BUYER)
    assert invoke(m) is None and type(m.error) is HTTPException and m.error.status_code==400 and m.error.detail=='قبلاً بررسی شده است.'
    assert m.events==['get_topup','approve_topup','get_topup'] and logs(m)==before and not m.admin_messages and m.db.get_wallet_credit(BUYER)==wallet

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('amount',[1,1234])
def test_admin_topup_success_repeat(mini,monkeypatch,tmp_path,representation,marker,amount):
    m=mini;prepare(m,monkeypatch,tmp_path,representation,marker)
    with m.raw_conn() as c:c.execute('UPDATE wallet_topups SET amount=? WHERE id=?',(amount,m.tid))
    before=isolated(m)
    assert invoke(m)=={'ok':True} and m.error is None
    assert m.events==['get_topup','approve_topup','get_topup','add_wallet_credit','log_admin_action','token','send']
    assert m.args==[('get_topup',(m.tid,),{}),('approve_topup',(m.tid,),{}),('get_topup',(m.tid,),{}),('add_wallet_credit',(BUYER,amount),{})]
    assert logs(m)==[expected_log(m)] and m.admin_args==[(9001,*expected_log(m)[1:4],m.tid)]
    assert m.admin_messages==[('synthetic-admin-token',BUYER,f'✅ شارژ کیف پول شما به مبلغ {amount:,} تومان تایید شد.')]
    assert status(m)=='approved' and m.db.get_wallet_credit(BUYER)==777+amount
    assert_isolated(m,before);repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['approved','rejected','processing','missing','get_topup','approve_topup','add_wallet_credit','lookup_sql','approval_sql','approval_commit','wallet_sql','log_admin_action','token','lost_claim','disappeared'])
def test_admin_topup_fault_retry(mini,monkeypatch,tmp_path,representation,scenario):
    m=mini;prepare(m,monkeypatch,tmp_path,representation,scenario=scenario);before=isolated(m)
    assert invoke(m) is None
    terminal=['approved','rejected','processing','lost_claim','disappeared']
    if scenario in terminal+['missing']:
        assert type(m.error) is HTTPException and m.error.status_code==(404 if scenario=='missing' else 400)
        assert m.error.detail==('یافت نشد.' if scenario=='missing' else 'قبلاً بررسی شده است.')
    else:
        import sqlite3
        cls=sqlite3.OperationalError if scenario in ['lookup_sql','approval_sql','approval_commit','wallet_sql'] else RuntimeError
        assert type(m.error) is cls and str(m.error)==('synthetic direct SQL fault' if cls is sqlite3.OperationalError else 'synthetic admin fault' if scenario in ['token','log_admin_action'] else 'synthetic topup fault')
    expected=scenario if scenario in ['approved','rejected','processing'] else None if scenario in ['missing','disappeared'] else 'rejected' if scenario=='lost_claim' else 'approved' if scenario in ['add_wallet_credit','wallet_sql','log_admin_action','token'] else 'pending'
    assert status(m)==expected and m.db.get_wallet_credit(BUYER)==(2011 if scenario in ['log_admin_action','token'] else 777)
    seq=['get_topup']
    if scenario not in ['missing','get_topup','lookup_sql']:
        seq+=['approve_topup','get_topup']
        if scenario=='approve_topup':seq=seq[:2]
        elif scenario in ['add_wallet_credit','wallet_sql','log_admin_action','token']:
            seq+=['add_wallet_credit']
            if scenario in ['log_admin_action','token']:seq+=['log_admin_action']
            if scenario=='token':seq+=['token']
    assert m.events==seq
    assert logs(m)==([expected_log(m)] if scenario=='token' else []) and not m.admin_messages
    assert_isolated(m,before)
    if scenario in ['get_topup','approve_topup','lookup_sql','approval_sql','approval_commit']:
        m.fault=None;m.events.clear();assert invoke(m)=={'ok':True} and m.db.get_wallet_credit(BUYER)==2011
        assert logs(m)==[expected_log(m)] and len(m.admin_messages)==1
    if scenario in ['missing','disappeared']:
        m.fault=None;assert invoke(m) is None and m.error.status_code==404
    else:repeat(m)
