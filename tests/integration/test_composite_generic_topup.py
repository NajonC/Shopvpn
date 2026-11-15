"""T050ij/ik independent generic topup credit/delivery/retry; actual approval/wallet SQL."""
import asyncio
import pytest
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_miniapp_plisio_topup import prepare as original_prepare,state,isolated
from tests.integration.test_composite_legacy_guards import as_row

def prepare(m,mp,representation='dict',marker='composite',scenario='success'):
    original_prepare(m,mp,representation,marker,scenario)
    m.db.update_crypto_invoice_status('synthetic-topup','completed')
    old=m.db.get_topup
    def get(key):
        row=old(key)
        return as_row(dict(row),representation) if row else None
    mp.setattr(m.db,'get_topup',get)
    m.events.clear();m.args.clear()

def invoke(m):
    m.error=None
    try:return asyncio.run(m.server._complete_generic_gateway_payment(m.db,m.tenant,m.invoice(m.iid)))
    except Exception as e:m.error=e;return None

def notice(m):
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':9999,'text':'✅ پرداخت تایید شد و 7 تومان به کیف پول شما اضافه شد.'})]

def repeat(m):
    before=state(m);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m) is None and m.error is None
    assert m.events==['approve_topup','get_topup','session','notify'] and state(m)==before
    notice(m)

def check_isolation(m,before):
    assert isolated(m)==before and m.invoice(m.iid)['status']=='completed' and m.invoice(m.sibling)['status']=='new'
    assert m.db.get_wallet_credit(REF)==0 and m.db.get_wallet_credit(9999)==0
    with m.db._get_conn() as c:
        assert c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.other_topup,)).fetchone()[0]=='pending'
        assert c.execute('SELECT count(*) FROM payment_webhook_logs').fetchone()[0]==0
    assert not m.delivery and not m.photos

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('amount',[1,1234])
def test_generic_topup_credit_message_isolation_repeat(mini,monkeypatch,representation,marker,amount):
    m=mini;prepare(m,monkeypatch,representation,marker)
    with m.db._get_conn() as c:c.execute('UPDATE wallet_topups SET amount=? WHERE id=?',(amount,m.tid))
    before=isolated(m)
    assert invoke(m) is None and m.error is None
    assert m.events==['approve_topup','get_topup','add_wallet_credit','session','notify']
    assert ('approve_topup',(m.tid,),{}) in m.args and ('add_wallet_credit',(BUYER,amount),{}) in m.args
    assert m.db.get_wallet_credit(BUYER)==777+amount
    with m.db._get_conn() as c:assert c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()[0]=='approved'
    check_isolation(m,before);notice(m);repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['approved','rejected','processing','missing','approve_topup','get_topup','add_wallet_credit','session','notify'])
def test_generic_topup_fault_boundaries_fresh_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario=scenario);before=isolated(m)
    assert invoke(m) is None
    faults=['approve_topup','get_topup','add_wallet_credit']
    if scenario in faults:assert isinstance(m.error,RuntimeError) and str(m.error)=='synthetic topup fault'
    else:assert m.error is None
    seq=['approve_topup','get_topup']
    if scenario not in ['approved','rejected','processing','missing']:seq+=['add_wallet_credit']
    if scenario in faults:seq=seq[:seq.index(scenario)+1]
    else:seq+=['session']+([] if scenario=='session' else ['notify'])
    assert m.events==seq
    assert m.db.get_wallet_credit(BUYER)==(2011 if scenario in ['session','notify'] else 777)
    with m.db._get_conn() as c:row=c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()
    expected=scenario if scenario in ['approved','rejected','processing'] else 'approved' if scenario in ['add_wallet_credit','session','notify'] else 'pending'
    assert (row[0] if row else None)==(None if scenario=='missing' else expected)
    check_isolation(m,before)
    assert len(m.messages)==int(scenario not in faults and scenario!='session')
    if scenario in ['approve_topup','get_topup']:
        m.fault=None;m.events.clear();m.messages.clear()
        assert invoke(m) is None and m.error is None and m.db.get_wallet_credit(BUYER)==2011
        assert m.events==['approve_topup','get_topup','add_wallet_credit','session','notify'];notice(m)
    repeat(m)
