"""T050il/im independent custom completion topup credit/delivery/retry; actual approval/wallet SQL."""
import asyncio
import pytest
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_miniapp_plisio_topup import prepare as original_prepare,state,isolated
from tests.integration.test_composite_legacy_guards import as_row

def prepare(m,mp,representation='dict',marker='composite',scenario='success'):
    original_prepare(m,mp,representation,marker,scenario)
    m.representation=representation
    m.sibling=m.db.create_custom_gateway_invoice(72,'custom-sibling','wallet_topup',m.other_topup,REF,555)
    m.iid=m.db.create_custom_gateway_invoice(71,'custom-topup','wallet_topup',m.tid,9999,7)
    assert m.iid!=m.tid
    m.invoice=m.db.get_custom_gateway_invoice
    old_update=m.db.update_custom_gateway_invoice_status
    def update(*a,**kw):
        m.events.append('update_invoice');m.args.append(('update_invoice',a,kw))
        if m.fault=='update_invoice':raise RuntimeError('synthetic topup fault')
        return old_update(*a,**kw)
    mp.setattr(m.db,'update_custom_gateway_invoice_status',update)
    real=m.server._complete_generic_gateway_payment
    async def generic(db,tenant,invoice):
        m.events.append('generic');m.args.append(('generic',(db,tenant,dict(invoice)),{}))
        assert m.invoice(m.iid)['status']=='completed'
        if m.fault=='generic':raise RuntimeError('synthetic topup fault')
        return await real(db,tenant,invoice)
    mp.setattr(m.server,'_complete_generic_gateway_payment',generic)
    old=m.db.get_topup
    def get(key):
        row=old(key)
        return as_row(dict(row),representation) if row else None
    mp.setattr(m.db,'get_topup',get)
    m.events.clear();m.args.clear()

def invoke(m):
    m.error=None
    m.supplied=dict(m.invoice(m.iid))
    try:return asyncio.run(m.server._complete_custom_gateway_payment(m.db,m.tenant,as_row(m.supplied,m.representation)))
    except Exception as e:m.error=e;return None

def notice(m):
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':9999,'text':'✅ پرداخت تایید شد و 7 تومان به کیف پول شما اضافه شد.'})]

def repeat(m):
    before=state(m);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m) is None and m.error is None
    assert m.events==[] and state(m)==before and not m.messages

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
def test_custom_topup_credit_message_isolation_repeat(mini,monkeypatch,representation,marker,amount):
    m=mini;prepare(m,monkeypatch,representation,marker)
    with m.db._get_conn() as c:c.execute('UPDATE wallet_topups SET amount=? WHERE id=?',(amount,m.tid))
    before=isolated(m)
    assert invoke(m) is None and m.error is None
    assert m.events==['update_invoice','generic','approve_topup','get_topup','add_wallet_credit','session','notify']
    assert ('update_invoice',(m.iid,'completed'),{}) in m.args
    assert ('generic',(m.db,m.tenant,m.supplied),{}) in m.args
    assert ('approve_topup',(m.tid,),{}) in m.args and ('add_wallet_credit',(BUYER,amount),{}) in m.args
    assert m.db.get_wallet_credit(BUYER)==777+amount
    with m.db._get_conn() as c:assert c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()[0]=='approved'
    check_isolation(m,before);notice(m);repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['completed','update_invoice','generic','approved','rejected','processing','missing','approve_topup','get_topup','add_wallet_credit','session','notify'])
def test_custom_topup_fault_boundaries_fresh_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario=scenario);before=isolated(m)
    if scenario=='completed':m.db.update_custom_gateway_invoice_status(m.iid,'completed');m.events.clear();m.args.clear()
    assert invoke(m) is None
    faults=['update_invoice','generic','approve_topup','get_topup','add_wallet_credit']
    if scenario in faults:assert isinstance(m.error,RuntimeError) and str(m.error)=='synthetic topup fault'
    else:assert m.error is None
    seq=['update_invoice','generic','approve_topup','get_topup']
    if scenario not in ['approved','rejected','processing','missing']:seq+=['add_wallet_credit']
    if scenario in faults:seq=seq[:seq.index(scenario)+1]
    else:seq+=['session']+([] if scenario=='session' else ['notify'])
    if scenario=='completed':seq=[]
    assert m.events==seq
    assert m.db.get_wallet_credit(BUYER)==(2011 if scenario in ['session','notify'] else 777)
    with m.db._get_conn() as c:row=c.execute('SELECT status FROM wallet_topups WHERE id=?',(m.tid,)).fetchone()
    expected=scenario if scenario in ['approved','rejected','processing'] else 'approved' if scenario in ['add_wallet_credit','session','notify'] else 'pending'
    assert (row[0] if row else None)==(None if scenario=='missing' else expected)
    if scenario=='update_invoice':
        assert m.invoice(m.iid)['status']=='new' and isolated(m)==before
    else:check_isolation(m,before)
    assert len(m.messages)==int(scenario not in faults and scenario not in ['session','completed'])
    if scenario=='update_invoice':
        m.fault=None;m.events.clear();m.messages.clear()
        assert invoke(m) is None and m.error is None and m.db.get_wallet_credit(BUYER)==2011
        assert m.events==['update_invoice','generic','approve_topup','get_topup','add_wallet_credit','session','notify'];notice(m)
    repeat(m)
