"""T050id/ie direct reseller completion; real helper and SQL, synthetic Telegram."""
import asyncio
import pytest
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER
from tests.integration.test_composite_miniapp_plisio_reseller import prepare,state,isolated,check_state,check_message

def invoke(m):
    m.error=None
    try:return asyncio.run(m.server._complete_reseller_gateway_payment(m.db,m.auth[2],m.invoice(m.iid)))
    except Exception as e:m.error=e;return None

def repeat(m):
    before=state(m);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m) is False and m.error is None
    assert m.events==['complete_reseller_request_gateway_payment'] and state(m)==before and not m.messages

def sequence(tier):
    seq=['complete_reseller_request_gateway_payment']
    if tier:seq+=['switch_agent_tier']
    if tier=='bronze':seq+=['enable_inline_reseller']
    if tier in ['bronze','silver']:seq+=['set_user_reseller_tier']
    return seq+['get_reseller_request']+(['get_reseller_tier'] if tier else [])+['session','notify']

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('tier',['bronze','silver','gold','vip',None])
@pytest.mark.parametrize('marker',[None,'legacy','unrelated'])
def test_direct_reseller_success_delivery_repeat(mini,monkeypatch,representation,tier,marker):
    m=mini;prepare(m,monkeypatch,representation,tier,marker);before=isolated(m)
    assert invoke(m) is True and m.error is None
    assert m.events==sequence(tier)
    assert ('complete_reseller_request_gateway_payment',(m.rid,),{}) in m.args
    if tier:assert ('switch_agent_tier',(BUYER,tier),{}) in m.args
    if tier=='bronze':assert ('enable_inline_reseller',(BUYER,17),{}) in m.args
    if tier in ['bronze','silver']:assert ('set_user_reseller_tier',(BUYER,tier,23 if tier=='silver' else None),{}) in m.args
    check_state(m,tier);check_message(m,tier)
    assert isolated(m)==before and m.db.get_wallet_credit(BUYER)==777
    assert m.invoice(m.iid)['status']==m.invoice(m.other_invoice)['status']=='new'
    with m.db._get_conn() as c:assert c.execute('SELECT count(*) FROM payment_webhook_logs').fetchone()[0]==0
    repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['product','request'])
@pytest.mark.parametrize('scenario',['success','complete_reseller_request_gateway_payment'])
def test_direct_composite_refusal_before_effects(mini,monkeypatch,representation,marker,scenario):
    m=mini;prepare(m,monkeypatch,representation,marker=marker,scenario=scenario);before=state(m)
    invoke(m)
    if state(m)!=before or m.messages or m.events:
        raise AssertionError('composite direct reseller must refuse before business effects')
    assert 'composite' in str(m.error).lower()

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['completed','awaiting_bot_info','pending_review','missing','complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier','disappeared','session','notify'])
def test_direct_reseller_fault_and_retry(mini,monkeypatch,representation,scenario):
    tier='bronze' if scenario in ['enable_inline_reseller','set_user_reseller_tier'] else 'gold'
    m=mini;prepare(m,monkeypatch,representation,tier,scenario=scenario);before=isolated(m)
    terminal=scenario in ['completed','awaiting_bot_info','pending_review','missing']
    errors=['complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier']
    assert invoke(m) is (None if scenario in errors else False if terminal or scenario=='disappeared' else True)
    if scenario in errors:assert isinstance(m.error,RuntimeError) and str(m.error)=='synthetic reseller fault'
    else:assert m.error is None
    seq=sequence(tier)
    if terminal:seq=seq[:1]
    elif scenario in errors:seq=seq[:seq.index(scenario)+1]
    elif scenario=='disappeared':seq=seq[:seq.index('get_reseller_request')+1]
    elif scenario=='session':seq=seq[:-1]
    assert m.events==seq
    with m.db._get_conn() as c:
        r=c.execute('SELECT * FROM reseller_requests WHERE id=?',(m.rid,)).fetchone()
        u=c.execute('SELECT * FROM users WHERE telegram_id=?',(BUYER,)).fetchone()
    committed=not terminal and scenario!='complete_reseller_request_gateway_payment'
    assert (r['status'] if r else None)==(None if scenario in ['missing','disappeared'] else scenario if terminal else ('completed' if tier=='bronze' else 'awaiting_bot_info') if committed else 'awaiting_payment')
    enabled=scenario=='set_user_reseller_tier'
    assert u['inline_reseller_enabled']==int(enabled)
    assert u['reseller_tier'] is None and u['reseller_discount_percent'] is None
    assert u['inline_reseller_commission_percent']==(17 if enabled else None)
    assert isolated(m)==before and m.db.get_wallet_credit(BUYER)==777
    assert m.invoice(m.iid)['status']=='new' and len(m.messages)==int(scenario=='notify')
    if scenario=='complete_reseller_request_gateway_payment':
        m.events.clear();m.fault=None;assert invoke(m) is True and m.error is None;check_state(m,tier);check_message(m,tier)
    else:repeat(m)
