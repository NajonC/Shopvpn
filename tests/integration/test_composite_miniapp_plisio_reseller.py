"""T050hz/ia independent signed Plisio reseller callback; real signature/SQL, synthetic transport."""
import asyncio
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_miniapp_paid_stock_alerts import prepare as paid_prepare
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_legacy_guards import as_row
GATEWAY='plisio'

def prepare(m,mp,representation='dict',tier='gold',marker=None,scenario='success',outcome='completed'):
    paid_prepare(m,mp,representation,'composite' if marker=='unrelated' else None,'order')
    m.auth[2].db=m.db
    m.rid=m.db.create_reseller_request(BUYER,20,'synthetic request',supply_model='fixed_product',supply_product_id=m.pid,supply_qty=2,tier_code=tier)
    m.sibling=m.db.create_reseller_request(REF,99,'sibling',tier_code='vip')
    with m.db._get_conn() as c:c.execute("UPDATE reseller_requests SET status='awaiting_payment',commission_percent=17,discount_percent=23 WHERE id=?",(m.rid,))
    m.other_invoice=m.db.create_crypto_invoice('synthetic-sibling','reseller_request',m.sibling,REF,555,5550)
    m.iid=m.db.create_crypto_invoice('synthetic-reseller','reseller_request',m.rid,9999,7,70)
    assert m.iid!=m.rid
    m.invoice=m.db.get_crypto_invoice
    m.db.set_setting('plisio_api_key','synthetic-reseller-key')
    old=m.db.get_crypto_invoice_by_txn
    mp.setattr(m.db,'get_crypto_invoice_by_txn',lambda txn:as_row(dict(old(txn)),representation) if old(txn) else None)
    m.outcome=outcome
    for name,target in [('get_product',m.pid),('get_reseller_request',m.rid)]:
        original=getattr(m.db,name)
        def row(key,_old=original,_name=name,_target=target):
            r=_old(key)
            if r is None:return None
            d=dict(r)
            if key==_target and marker==('request' if _name=='get_reseller_request' else 'product'):d['service_kind']='composite'
            if key==_target and marker=='legacy':d['service_kind']='legacy'
            return as_row(d,representation)
        mp.setattr(m.db,name,row)
    with m.db._get_conn() as c:
        for table in ['products','reseller_requests']:
            if 'service_kind' not in [r[1] for r in c.execute('PRAGMA table_info('+table+')')]:c.execute('ALTER TABLE '+table+' ADD COLUMN service_kind TEXT')
        if marker in ['product','request']:
            c.execute('UPDATE '+('products' if marker=='product' else 'reseller_requests')+' SET service_kind=? WHERE id=?',('composite',m.pid if marker=='product' else m.rid))
    if scenario in ['completed','awaiting_bot_info','pending_review']:
        with m.db._get_conn() as c:c.execute('UPDATE reseller_requests SET status=? WHERE id=?',(scenario,m.rid))
    if scenario=='missing':
        with m.db._get_conn() as c:c.execute('DELETE FROM reseller_requests WHERE id=?',(m.rid,))
    m.events=[];m.args=[];m.fault=scenario;m.messages.clear()
    for name in ['log_webhook_event','update_crypto_invoice_status','complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier']:
        original=getattr(m.db,name)
        def call(*a,_name=name,_old=original,**kw):
            m.events.append(_name);m.args.append((_name,a,kw))
            if m.fault==_name:raise RuntimeError('synthetic reseller fault')
            result=_old(*a,**kw)
            if m.fault=='disappeared' and _name=='complete_reseller_request_gateway_payment':
                with m.db._get_conn() as c:c.execute('DELETE FROM reseller_requests WHERE id=?',(m.rid,))
            return result
        mp.setattr(m.db,name,call)
    class Session:
        async def __aenter__(self):
            m.events.append('session')
            if m.fault=='session':raise RuntimeError('synthetic reseller fault')
            return self
        async def __aexit__(self,*a):return False
        async def post(self,url,json):
            m.events.append('notify');m.messages.append((url,json))
            if m.fault=='notify':raise RuntimeError('synthetic reseller fault')
    mp.setattr(m.server.aiohttp,'ClientSession',Session)

def invoke(m):
    import hmac,hashlib,json
    payload={'txn_id':'synthetic-reseller','status':m.outcome,'currency':'USDT_TRX','order_name':'نمایندگی مصنوعی'}
    payload['verify_hash']=hmac.new(b'synthetic-reseller-key',json.dumps(payload,separators=(',',':'),ensure_ascii=False).encode(),hashlib.sha1).hexdigest()
    async def body():return payload
    m.error=None
    try:return asyncio.run(m.server.api_plisio_webhook(SimpleNamespace(json=body),m.auth[2]))
    except Exception as e:m.error=e;return None

def state(m):
    with m.db._get_conn() as c:return {t:[tuple(r) for r in c.execute('SELECT * FROM '+t+' ORDER BY 1')] for t in ['users','reseller_requests','wallet_topups','orders','configs','products']}

def isolated(m):
    with m.db._get_conn() as c:return {t:[tuple(r) for r in c.execute('SELECT * FROM '+t+' ORDER BY 1')] for t in ['wallet_topups','orders','configs','products']}|{'sibling':tuple(c.execute('SELECT * FROM reseller_requests WHERE id=?',(m.sibling,)).fetchone()),'other_user':tuple(c.execute('SELECT * FROM users WHERE telegram_id=?',(REF,)).fetchone())}

def repeat(m):
    before=state(m);m.events.clear();m.messages.clear();m.fault=None
    assert invoke(m)=={'status':'already_completed'} and m.error is None
    assert m.events==['log_webhook_event'] and state(m)==before and not m.messages

def expected(tier):
    label={'bronze':'🥉 برنزی','silver':'🥈 نقره‌ای','gold':'🥇 طلایی','vip':'👑 VIP',None:'نمایندگی'}[tier]
    if tier in ['bronze','silver']:return f'✅ پرداخت هزینه {label} تایید شد و نمایندگی شما فعال شد.'+ ('\n📈 درصد کمیسیون: 17٪' if tier=='bronze' else '')
    return f'✅ پرداخت هزینه {label} تایید شد!\n\nحالا توکن بات نمایندگی خودتان را از @BotFather ارسال کنید تا فعال‌سازی ادامه پیدا کند:'

def check_state(m,tier):
    with m.db._get_conn() as c:
        req=c.execute('SELECT * FROM reseller_requests WHERE id=?',(m.rid,)).fetchone();u=c.execute('SELECT * FROM users WHERE telegram_id=?',(BUYER,)).fetchone()
    assert req['status']==('completed' if tier in ['bronze','silver'] else 'awaiting_bot_info')
    assert (u['reseller_tier'],u['reseller_discount_percent'],u['inline_reseller_enabled'],u['inline_reseller_commission_percent'])==(tier if tier in ['bronze','silver'] else None,23 if tier=='silver' else None,int(tier=='bronze'),17 if tier=='bronze' else None)

def check_message(m,tier):
    payload={'chat_id':BUYER,'text':expected(tier)}
    if tier not in ['bronze','silver']:payload['reply_markup']={'inline_keyboard':[[{'text':'🚀 ادامه فعال‌سازی نمایندگی','callback_data':f'resreq_continue:{m.rid}'}]]}
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',payload)]

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('tier',['bronze','silver','gold','vip',None])
@pytest.mark.parametrize('marker',[None,'legacy','unrelated'])
def test_reseller_settlement_delivery_repeat(mini,monkeypatch,representation,tier,marker):
    m=mini;prepare(m,monkeypatch,representation,tier,marker);before=isolated(m)
    assert invoke(m)=={'status':'ok'} and m.error is None
    seq=['log_webhook_event','update_crypto_invoice_status','complete_reseller_request_gateway_payment']
    if tier:seq+=['switch_agent_tier']
    if tier=='bronze':seq+=['enable_inline_reseller']
    if tier in ['bronze','silver']:seq+=['set_user_reseller_tier']
    seq+=['get_reseller_request']+(['get_reseller_tier'] if tier else [])+['session','notify']
    assert m.events==seq
    assert ('complete_reseller_request_gateway_payment',(m.rid,),{}) in m.args
    if tier:assert ('switch_agent_tier',(BUYER,tier),{}) in m.args
    if tier=='bronze':assert ('enable_inline_reseller',(BUYER,17),{}) in m.args
    if tier in ['bronze','silver']:assert ('set_user_reseller_tier',(BUYER,tier,23 if tier=='silver' else None),{}) in m.args
    check_state(m,tier);check_message(m,tier)
    assert isolated(m)==before and m.db.get_wallet_credit(BUYER)==777
    assert m.invoice(m.iid)['status']=='completed' and m.invoice(m.other_invoice)['status']=='new'
    with m.db._get_conn() as c:logs=list(c.execute('SELECT * FROM payment_webhook_logs'))
    assert len(logs)==1 and (logs[0]['gateway'],logs[0]['status'],logs[0]['verified'])==(GATEWAY,'completed',1)
    repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['product','request'])
@pytest.mark.parametrize('scenario',['success','complete_reseller_request_gateway_payment'])
def test_composite_reseller_refused_before_settlement(mini,monkeypatch,representation,marker,scenario):
    m=mini;prepare(m,monkeypatch,representation,marker=marker,scenario=scenario);before=state(m)
    invoke(m)
    if state(m)!=before or m.messages or any(x in m.events for x in ['log_webhook_event','update_crypto_invoice_status','complete_reseller_request_gateway_payment','switch_agent_tier','session']):
        raise AssertionError('composite reseller settlement must refuse before business effects')
    assert 'composite' in str(m.error).lower()

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['completed','awaiting_bot_info','pending_review','missing','update_crypto_invoice_status','log_webhook_event','complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier','disappeared','session','notify'])
def test_reseller_faults_fresh_retry(mini,monkeypatch,representation,scenario):
    tier='bronze' if scenario in ['enable_inline_reseller','set_user_reseller_tier'] else 'gold'
    m=mini;prepare(m,monkeypatch,representation,tier,scenario=scenario);before=isolated(m)
    errors=['update_crypto_invoice_status','log_webhook_event','complete_reseller_request_gateway_payment','switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier']
    assert invoke(m)==(None if scenario in errors else {'status':'ok'})
    if scenario in errors:assert isinstance(m.error,RuntimeError) and str(m.error)=='synthetic reseller fault'
    else:assert m.error is None
    seq=['log_webhook_event','update_crypto_invoice_status','complete_reseller_request_gateway_payment']
    terminal=scenario in ['completed','awaiting_bot_info','pending_review','missing']
    if not terminal:
        seq+=['switch_agent_tier']
        if tier=='bronze':seq+=['enable_inline_reseller','set_user_reseller_tier']
        seq+=['get_reseller_request']
        if scenario!='disappeared':seq+=['get_reseller_tier','session']+([] if scenario=='session' else ['notify'])
    if scenario in errors:seq=seq[:seq.index(scenario)+1]
    assert m.events==seq
    assert m.invoice(m.iid)['status']==('new' if scenario in ['log_webhook_event','update_crypto_invoice_status'] else 'completed')
    with m.db._get_conn() as c:r=c.execute('SELECT * FROM reseller_requests WHERE id=?',(m.rid,)).fetchone()
    committed=scenario in ['switch_agent_tier','enable_inline_reseller','set_user_reseller_tier','get_reseller_request','get_reseller_tier','session','notify']
    assert (r['status'] if r else None)==(None if scenario in ['missing','disappeared'] else scenario if terminal else ('completed' if tier=='bronze' else 'awaiting_bot_info') if committed else 'awaiting_payment')
    assert isolated(m)==before and m.db.get_wallet_credit(BUYER)==777
    assert len(m.messages)==int(scenario=='notify')
    if scenario in ['log_webhook_event','update_crypto_invoice_status']:
        m.events.clear();m.fault=None;assert invoke(m)=={'status':'ok'} and m.error is None;check_state(m,tier);check_message(m,tier)
    else:repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('outcome',['new','pending','pending internal','expired','cancelled','error','unknown'])
def test_reseller_noncompleted_no_settlement(mini,monkeypatch,representation,outcome):
    m=mini;prepare(m,monkeypatch,representation,outcome=outcome);before=state(m)
    for _ in range(2):
        m.events.clear();assert invoke(m)=={'status':'ok'} and m.error is None
        assert m.events==['log_webhook_event','update_crypto_invoice_status'] and state(m)==before and not m.messages
        assert m.invoice(m.iid)['status']==('pending' if outcome in ['new','pending','pending internal'] else outcome)
