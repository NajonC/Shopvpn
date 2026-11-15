"""T050ir/is independent direct rejection: real SQL/commit, no upstream caller."""
from contextlib import contextmanager
from datetime import datetime
import sqlite3
import pytest
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF
from tests.integration.test_composite_miniapp_plisio_topup import prepare as original_prepare,state

def prepare(m,mp,marker='composite',amount=1234,receipt=None,scenario='success'):
    original_prepare(m,mp,'dict',marker,scenario)
    m.raw_conn=m.db._get_conn;m.sql_events=[];m.interleaved=False
    with m.raw_conn() as c:
        c.execute("UPDATE wallet_topups SET amount=?,receipt_file_id=?,updated_at='old-updated' WHERE id=?",(amount,receipt,m.tid))
    @contextmanager
    def connection():
        with m.raw_conn() as c:
            touched=False
            class Proxy:
                def execute(self,sql,args=()):
                    nonlocal touched
                    if sql.startswith('UPDATE wallet_topups SET status='):
                        touched=True;m.sql_events.append(('reject_sql',sql,tuple(args)))
                        if m.fault=='reject_sql':raise sqlite3.OperationalError('synthetic reject SQL fault')
                        if scenario in ['lost_claim','disappeared'] and not m.interleaved:
                            m.interleaved=True
                            if scenario=='lost_claim':c.execute("UPDATE wallet_topups SET status='processing' WHERE id=?",(m.tid,))
                            else:c.execute('DELETE FROM wallet_topups WHERE id=?',(m.tid,))
                    return c.execute(sql,args)
            yield Proxy()
            if touched:
                m.sql_events.append(('reject_commit',))
                if m.fault=='reject_commit':raise sqlite3.OperationalError('synthetic reject SQL fault')
    mp.setattr(m.db,'_get_conn',connection)
    m.events.clear();m.args.clear();m.sql_events.clear()

def invoke(m):
    m.error=None
    try:return m.db.reject_topup(m.tid)
    except Exception as e:m.error=e;return None

def selected(m):
    with m.raw_conn() as c:r=c.execute('SELECT * FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()
    return dict(r) if r else None

def untouched(m):
    snapshot=state(m)
    snapshot['wallet_topups']=[r for r in snapshot['wallet_topups'] if r[0]!=m.tid]
    with m.raw_conn() as c:
        snapshot['invoices']=[tuple(r) for r in c.execute('SELECT * FROM crypto_invoices ORDER BY id')]
        snapshot['admin_logs']=[tuple(r) for r in c.execute('SELECT * FROM admin_logs ORDER BY id')]
        snapshot['webhooks']=[tuple(r) for r in c.execute('SELECT * FROM payment_webhook_logs ORDER BY id')]
    return snapshot

def check(m,before):
    assert untouched(m)==before and m.events==[] and m.args==[]
    assert not m.messages and not m.delivery and not m.photos
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==0
    assert m.sql_events[0][0]=='reject_sql' and m.sql_events[0][2][1]==m.tid
    datetime.fromisoformat(m.sql_events[0][2][0])

def repeat(m):
    m.fault=None;before=state(m);m.sql_events.clear()
    assert invoke(m) is False and m.error is None and state(m)==before
    assert [x[0] for x in m.sql_events]==['reject_sql','reject_commit']

@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('amount',[1,1234])
@pytest.mark.parametrize('receipt',[None,'synthetic-receipt'])
def test_direct_reject_success_isolation_repeat(mini,monkeypatch,marker,amount,receipt):
    m=mini;prepare(m,monkeypatch,marker,amount,receipt);before=untouched(m);row=selected(m)
    assert invoke(m) is True and m.error is None
    assert m.sql_events[0][2][0]!=row['updated_at']
    expected={**row,'status':'rejected','updated_at':m.sql_events[0][2][0]}
    assert selected(m)==expected and [x[0] for x in m.sql_events]==['reject_sql','reject_commit']
    check(m,before);repeat(m)

@pytest.mark.parametrize('scenario',['approved','rejected','processing','missing','reject_sql','reject_commit','lost_claim','disappeared'])
def test_direct_reject_fault_retry(mini,monkeypatch,scenario):
    m=mini;prepare(m,monkeypatch,scenario=scenario);before=untouched(m);row=selected(m)
    assert invoke(m) is (None if scenario in ['reject_sql','reject_commit'] else False)
    if scenario in ['reject_sql','reject_commit']:assert type(m.error) is sqlite3.OperationalError and str(m.error)=='synthetic reject SQL fault'
    else:assert m.error is None
    expected=None if scenario in ['missing','disappeared'] else {**row,'status':'processing'} if scenario=='lost_claim' else row
    assert selected(m)==expected
    assert [x[0] for x in m.sql_events]==(['reject_sql'] if scenario=='reject_sql' else ['reject_sql','reject_commit'])
    check(m,before)
    if scenario in ['reject_sql','reject_commit']:
        m.fault=None;m.sql_events.clear();assert invoke(m) is True and m.error is None
        assert selected(m)=={**row,'status':'rejected','updated_at':m.sql_events[0][2][0]}
    repeat(m)
