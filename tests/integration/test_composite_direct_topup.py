"""T050in/io independent direct approval: real SQL, synthetic faults/interleavings."""
from contextlib import contextmanager
import sqlite3
import pytest
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF
from tests.integration.test_composite_miniapp_plisio_topup import prepare as original_prepare,state,isolated
from tests.integration.test_composite_legacy_guards import as_row

def prepare(m,mp,representation='dict',marker='composite',scenario='success'):
    original_prepare(m,mp,representation,marker,scenario)
    m.raw_conn=m.db._get_conn;m.sql_events=[];m.interleaved=False
    old=m.db.get_topup
    def get(key):
        row=old(key)
        if row and scenario in ['lost_claim','disappeared'] and not m.interleaved:
            m.interleaved=True
            with m.raw_conn() as c:
                if scenario=='lost_claim':c.execute("UPDATE wallet_topups SET status='rejected' WHERE id=?",(key,))
                else:c.execute('DELETE FROM wallet_topups WHERE id=?',(key,))
        return as_row(dict(row),representation) if row else None
    mp.setattr(m.db,'get_topup',get)
    old_credit=m.db.add_wallet_credit
    def credit(*a,**kw):
        with m.raw_conn() as c:assert c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()[0]=='approved'
        return old_credit(*a,**kw)
    mp.setattr(m.db,'add_wallet_credit',credit)
    @contextmanager
    def connection():
        with m.raw_conn() as c:
            touched=False
            class Proxy:
                def execute(self,sql,args=()):
                    nonlocal touched
                    kind=None
                    if sql.startswith('SELECT * FROM wallet_topups WHERE id='):kind='lookup_sql'
                    if sql.startswith('UPDATE wallet_topups SET status='):kind='approval_sql';touched=True
                    if sql.startswith('UPDATE users SET referral_credit'):kind='wallet_sql'
                    if kind:
                        m.sql_events.append((kind,tuple(args)))
                        if m.fault==kind:raise sqlite3.OperationalError('synthetic direct SQL fault')
                    return c.execute(sql,args)
            yield Proxy()
            if touched:
                m.sql_events.append(('approval_commit',()))
                if m.fault=='approval_commit':raise sqlite3.OperationalError('synthetic direct SQL fault')
    mp.setattr(m.db,'_get_conn',connection)
    m.events.clear();m.args.clear();m.sql_events.clear()

def invoke(m):
    m.error=None
    try:return m.db.approve_topup(m.tid)
    except Exception as e:m.error=e;return None

def status(m):
    with m.raw_conn() as c:r=c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()
    return r[0] if r else None

def isolation(m,before):
    assert isolated(m)==before and not m.messages and not m.delivery and not m.photos
    assert m.db.get_wallet_credit(REF)==0 and m.db.get_wallet_credit(9999)==0
    with m.raw_conn() as c:
        assert c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.other_topup,)).fetchone()[0]=='pending'
        assert c.execute('SELECT count(*) FROM payment_webhook_logs').fetchone()[0]==0
        assert [r[0] for r in c.execute('SELECT status FROM crypto_invoices ORDER BY id')]==['new','new']

def repeat(m):
    m.fault=None;before=state(m);m.events.clear();m.args.clear();m.sql_events.clear()
    assert invoke(m) is False and m.error is None
    assert m.events==['approve_topup','get_topup'] and state(m)==before
    assert [x[0] for x in m.sql_events]==(['lookup_sql'] if status(m) is None else ['lookup_sql','approval_sql','approval_commit'])

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('amount',[1,1234])
def test_direct_topup_admission_credit_isolation_repeat(mini,monkeypatch,representation,marker,amount):
    m=mini;prepare(m,monkeypatch,representation,marker)
    with m.raw_conn() as c:c.execute('UPDATE wallet_topups SET amount=? WHERE id=?',(amount,m.tid))
    before=isolated(m)
    assert invoke(m) is True and m.error is None
    assert m.events==['approve_topup','get_topup','add_wallet_credit']
    assert m.args==[('approve_topup',(m.tid,),{}),('get_topup',(m.tid,),{}),('add_wallet_credit',(BUYER,amount),{})]
    assert [x[0] for x in m.sql_events]==['lookup_sql','approval_sql','approval_commit','wallet_sql']
    assert m.sql_events[0][1]==(m.tid,) and m.sql_events[1][1][1]==m.tid and m.sql_events[-1][1]==(amount,BUYER)
    assert status(m)=='approved' and m.db.get_wallet_credit(BUYER)==777+amount
    isolation(m,before);repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['approved','rejected','processing','missing','get_topup','add_wallet_credit','lookup_sql','approval_sql','approval_commit','wallet_sql','lost_claim','disappeared'])
def test_direct_topup_faults_sql_lost_claim_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario=scenario);before=isolated(m)
    faults=['get_topup','add_wallet_credit','lookup_sql','approval_sql','approval_commit','wallet_sql']
    assert invoke(m) is (None if scenario in faults else False)
    if scenario in faults:
        cls=RuntimeError if scenario in ['get_topup','add_wallet_credit'] else sqlite3.OperationalError
        assert type(m.error) is cls and str(m.error)==('synthetic topup fault' if cls is RuntimeError else 'synthetic direct SQL fault')
    else:assert m.error is None
    expected=scenario if scenario in ['approved','rejected','processing'] else None if scenario in ['missing','disappeared'] else 'rejected' if scenario=='lost_claim' else 'approved' if scenario in ['add_wallet_credit','wallet_sql'] else 'pending'
    assert status(m)==expected and m.db.get_wallet_credit(BUYER)==777
    assert m.events==['approve_topup','get_topup']+(['add_wallet_credit'] if scenario in ['add_wallet_credit','wallet_sql'] else [])
    sql=['lookup_sql'] if scenario!='get_topup' else []
    if scenario not in ['get_topup','lookup_sql','missing']:sql+=['approval_sql']
    if scenario not in ['get_topup','lookup_sql','missing','approval_sql']:sql+=['approval_commit']
    if scenario=='wallet_sql':sql+=['wallet_sql']
    assert [x[0] for x in m.sql_events]==sql
    isolation(m,before)
    if scenario in ['get_topup','lookup_sql','approval_sql','approval_commit']:
        m.fault=None;m.events.clear();m.sql_events.clear()
        assert invoke(m) is True and m.error is None and m.db.get_wallet_credit(BUYER)==2011
        assert status(m)=='approved' and m.events==['approve_topup','get_topup','add_wallet_credit']
    repeat(m)
