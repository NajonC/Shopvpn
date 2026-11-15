"""T050ih/ii independent custom reseller completion; real helper and SQL, synthetic Telegram."""
import asyncio
import pytest
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER
from tests.integration.test_composite_miniapp_plisio_reseller import prepare as original_prepare,state,isolated,check_state,check_message

def prepare(m,mp,*args,**kwargs):
    original_prepare(m,mp,*args,**kwargs)
    m.other_invoice=m.db.create_custom_gateway_invoice(72,'custom-sibling','reseller_request',m.sibling,9999,7)
    m.iid=m.db.create_custom_gateway_invoice(71,'custom-reseller','reseller_request',m.rid,9999,7)
    m.invoice=m.db.get_custom_gateway_invoice
    assert m.iid!=m.rid
    old_update=m.db.update_custom_gateway_invoice_status
    def update(*a,**kw):
        m.events.append('update_custom_gateway_invoice_status');m.args.append(('update_custom_gateway_invoice_status',a,kw))
        if m.fault=='update_custom_gateway_invoice_status':raise RuntimeError('synthetic reseller fault')
        return old_update(*a,**kw)
    mp.setattr(m.db,'update_custom_gateway_invoice_status',update)
    real_generic=m.server._complete_generic_gateway_payment
    async def generic(db,tenant,invoice):
        m.events.append('generic_helper');m.args.append(('generic_helper',(db,tenant,dict(invoice)),{}))
        assert m.invoice(m.iid)['status']=='completed'
        if m.fault=='generic_helper':raise RuntimeError('synthetic reseller fault')
        return await real_generic(db,tenant,invoice)
    mp.setattr(m.server,'_complete_generic_gateway_payment',generic)
    m.events.clear();m.args.clear()
    real=m.server._complete_reseller_gateway_payment
    async def reseller(db,tenant,invoice):
        m.events.append('reseller_helper');m.args.append(('reseller_helper',(db,tenant,dict(invoice)),{}))
        if m.fault=='reseller_helper':raise RuntimeError('synthetic reseller fault')
        return await real(db,tenant,invoice)
    mp.setattr(m.server,'_complete_reseller_gateway_payment',reseller)

def invoke(m):
    m.error=None
    m.supplied=dict(m.invoice(m.iid))
    try:return asyncio.run(m.server._complete_custom_gateway_payment(m.db,m.auth[2],m.invoice(m.iid)))
    except Exception as e:m.error=e;return None

def repeat(m):
    before=state(m);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m) is None and m.error is None
    assert m.events==[] and state(m)==before and not m.messages

def sequence(tier):
    seq=['update_custom_gateway_invoice_status','generic_helper','reseller_helper','complete_reseller_request_gateway_payment']
    if tier:seq+=['switch_agent_tier']
    if tier=='bronze':seq+=['enable_inline_reseller']
    if tier in ['bronze','silver']:seq+=['set_user_reseller_tier']
    return seq+['get_reseller_request']+(['get_reseller_tier'] if tier else [])+['session','notify']

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('tier',['bronze','silver','gold','vip',None])
@pytest.mark.parametrize('marker',[None,'legacy','unrelated'])
def test_custom_reseller_success_delivery_repeat(mini,monkeypatch,representation,tier,marker):
    m=mini;prepare(m,monkeypatch,representation,tier,marker);before=isolated(m)
    assert invoke(m) is None and m.error is None
    assert m.events==sequence(tier)
    supplied=m.supplied
    assert ('generic_helper',(m.db,m.auth[2],supplied),{}) in m.args
    assert ('reseller_helper',(m.db,m.auth[2],supplied),{}) in m.args
    assert ('update_custom_gateway_invoice_status',(m.iid,'completed'),{}) in m.args
    assert ('complete_reseller_request_gateway_payment',(m.rid,),{}) in m.args
    if tier:assert ('switch_agent_tier',(BUYER,tier),{}) in m.args
    if tier=='bronze':assert ('enable_inline_reseller',(BUYER,17),{}) in m.args
    if tier in ['bronze','silver']:assert ('set_user_reseller_tier',(BUYER,tier,23 if tier=='silver' else None),{}) in m.args
    check_state(m,tier);check_message(m,tier)
    assert isolated(m)==before and m.db.get_wallet_credit(BUYER)==777
    assert m.invoice(m.iid)['status']=='completed' and m.invoice(m.other_invoice)['status']=='new'
    with m.db._get_conn() as c:assert c.execute('SELECT count(*) FROM payment_webhook_logs').fetchone()[0]==0
    repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['product','request'])
@pytest.mark.parametrize('scenario',['success','complete_reseller_request_gateway_payment'])
def test_custom_composite_refusal_before_effects(mini,monkeypatch,representation,marker,scenario):
    m=mini;prepare(m,monkeypatch,representation,marker=marker,scenario=scenario);before=state(m);invoice_before=tuple(m.invoice(m.iid))
    invoke(m)
    if state(m)!=before or m.messages or m.events or tuple(m.invoice(m.iid))!=invoice_before:
        raise AssertionError('composite custom reseller must refuse before business effects')
    assert 'composite' in str(m.error).lower()

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['completed','awaiting_bot_info','pending_review','missing','update_custom_gateway_invoice_status','generic_helper','reseller_helper','complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier','disappeared','session','notify'])
def test_custom_reseller_fault_and_retry(mini,monkeypatch,representation,scenario):
    tier='bronze' if scenario in ['enable_inline_reseller','set_user_reseller_tier'] else 'gold'
    m=mini;prepare(m,monkeypatch,representation,tier,scenario=scenario);before=isolated(m)
    terminal=scenario in ['completed','awaiting_bot_info','pending_review','missing']
    errors=['update_custom_gateway_invoice_status','generic_helper','reseller_helper','complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier']
    assert invoke(m) is None
    if scenario in errors:assert isinstance(m.error,RuntimeError) and str(m.error)=='synthetic reseller fault'
    else:assert m.error is None
    seq=sequence(tier)
    if terminal:seq=seq[:4]
    elif scenario in errors:seq=seq[:seq.index(scenario)+1]
    elif scenario=='disappeared':seq=seq[:seq.index('get_reseller_request')+1]
    elif scenario=='session':seq=seq[:-1]
    assert m.events==seq
    with m.db._get_conn() as c:
        r=c.execute('SELECT * FROM reseller_requests WHERE id=?',(m.rid,)).fetchone()
        u=c.execute('SELECT * FROM users WHERE telegram_id=?',(BUYER,)).fetchone()
    committed=not terminal and scenario not in ['update_custom_gateway_invoice_status','generic_helper','reseller_helper','complete_reseller_request_gateway_payment']
    assert (r['status'] if r else None)==(None if scenario in ['missing','disappeared'] else scenario if terminal else ('completed' if tier=='bronze' else 'awaiting_bot_info') if committed else 'awaiting_payment')
    enabled=scenario=='set_user_reseller_tier'
    assert u['inline_reseller_enabled']==int(enabled)
    assert u['reseller_tier'] is None and u['reseller_discount_percent'] is None
    assert u['inline_reseller_commission_percent']==(17 if enabled else None)
    assert isolated(m)==before and m.db.get_wallet_credit(BUYER)==777
    assert m.invoice(m.iid)['status']==('new' if scenario=='update_custom_gateway_invoice_status' else 'completed') and len(m.messages)==int(scenario=='notify')
    if scenario=='update_custom_gateway_invoice_status':
        m.events.clear();m.fault=None;assert invoke(m) is None and m.error is None;check_state(m,tier);check_message(m,tier)
    else:repeat(m)
