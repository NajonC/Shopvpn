"""T050gp/gq: independent Plisio webhook inline STOCK effects and recovery.

Independently signed synthetic HMAC payload uses actual signature verification.
Resolved tenant supplied; no HTTP tenant authority claim. Fulfillment SQL is real;
Telegram transport is synthetic, actual scheduled web delivery is awaited.
"""
import asyncio
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_paid_stock_alerts import prepare as paid_prepare
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini, allocated, BUYER, REF, MAIN_TOKEN
from tests.integration.test_composite_ai_catalog_legacy import dump

GATEWAY='plisio'


def prepare(m,mp,representation='dict',kind=None,marker='product',quantity=2,stock=3):
    paid_prepare(m,mp,representation,kind,marker,remaining=1)
    # Inline callers have no low-stock alert call. Keep the actual helper installed
    # to catch accidental routing through a different fulfillment implementation.
    with m.db._get_conn() as conn:
        conn.execute('UPDATE orders SET quantity=? WHERE id=?',(quantity,m.oid))
        if stock==1:conn.execute('DELETE FROM configs WHERE product_id=? AND id NOT IN (SELECT id FROM configs WHERE product_id=? ORDER BY id LIMIT 1)',(m.pid,m.pid))
    m.iid=m.db.create_crypto_invoice('synthetic-inline','order',m.oid,9999,7,70)
    m.sibling=m.db.create_crypto_invoice('synthetic-sibling','order',m.oid,9999,17,170)
    m.tenant=m.auth[2];m.tenant.db=m.db
    m.db.set_setting('plisio_api_key','synthetic-inline-key')
    m.get_invoice=m.db.get_crypto_invoice
    m.events=[];m.fault=None
    for name in ['log_webhook_event','update_crypto_invoice_status','claim_order','take_unused_configs','approve_order','release_order_claim','reward_referrer_if_first_purchase']:
        old=getattr(m.db,name)
        def call(*a,_name=name,_old=old,**kw):
            m.events.append(_name)
            if m.fault==_name:raise RuntimeError('synthetic inline fault')
            return _old(*a,**kw)
        mp.setattr(m.db,name,call)
    m.events.clear();m.trace.clear()


def invoke(m):
    import hmac,hashlib,json
    payload={'txn_id':'synthetic-inline','status':'completed','currency':'USDT_TRX','order_name':'خرید مصنوعی'}
    payload['verify_hash']=hmac.new(b'synthetic-inline-key',json.dumps(payload,separators=(',',':'),ensure_ascii=False).encode(),hashlib.sha1).hexdigest()
    async def body():return payload
    request=SimpleNamespace(json=body,query_params={})
    async def run():
        tasks=[];loop=asyncio.get_running_loop();old=loop.get_task_factory()
        def factory(loop,coro,context=None):
            t=asyncio.Task(coro,loop=loop,context=context);tasks.append(t);return t
        loop.set_task_factory(factory);m.error=None
        try:
            try:result=await getattr(m.server,'api_plisio_webhook')(request,m.tenant)
            except Exception as error:m.error=error;result=None
            m.background=[x for x in await asyncio.gather(*tasks,return_exceptions=True) if isinstance(x,BaseException)]
            return result
        finally:loop.set_task_factory(old)
    result=asyncio.run(run())
    assert dict(m.db.get_product(m.other))==m.other_before
    assert m.get_invoice(m.sibling)['status']=='new'
    return result


def logs(m):
    with m.db._get_conn() as c:return [dict(r) for r in c.execute('SELECT * FROM payment_webhook_logs ORDER BY id')]


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('stock',[1,3])
def test_composite_before_verification_log_claim(mini,monkeypatch,representation,marker,stock):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,stock=stock);before=dump(m.db)
    for _ in range(2):
        invoke(m)
        assert not m.events and dump(m.db)==before and not m.messages and not m.delivery and not m.photos,'missing T053 independent '+GATEWAY+' inline STOCK admission'
        assert isinstance(m.error,HTTPException) and m.error.status_code==403 and 'composite' in m.error.detail.lower(),'missing T053 explicit inline STOCK refusal'
        assert 'vless://' not in m.error.detail and 'Mini Stock' not in m.error.detail and not m.background


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('quantity,stock',[(0,3),(2,3),(2,1)])
def test_inline_stock_effects_and_fresh_repeat(mini,monkeypatch,representation,kind,quantity,stock):
    m=mini;prepare(m,monkeypatch,representation,kind,quantity=quantity,stock=stock)
    assert invoke(m)=={'status':'ok'} and m.error is None and not m.background
    success=stock>1;qty=quantity or 1
    assert m.events==['log_webhook_event','update_crypto_invoice_status','claim_order','take_unused_configs',*(['approve_order','reward_referrer_if_first_purchase'] if success else ['release_order_claim'])]
    assert m.get_invoice(m.iid)['status']=='completed'
    assert allocated(m)==([(1,BUYER,m.oid)]*qty if success else [])
    if success:
        from datetime import datetime,timedelta
        with m.db._get_conn() as c:
            rows=list(c.execute('SELECT * FROM configs WHERE product_id=? ORDER BY id',(m.pid,)))
        assert [r['link'] for r in rows[:qty]]==[f'vless://mini-{i}' for i in range(qty)]
        assert all(datetime.fromisoformat(r['expires_at'])-datetime.fromisoformat(r['assigned_at'])==timedelta(days=30) for r in rows[:qty])
        assert m.db.get_order(m.oid)['config_id']==rows[0]['id']
    assert m.db.get_order(m.oid)['status']==('approved' if success else 'pending')
    assert allocated(m)==([(1,BUYER,m.oid)]*qty if success else [])
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==(23400 if success else 0)
    assert m.db.get_user(BUYER)['referral_first_purchase_rewarded']==int(success)
    assert m.db.get_product(m.pid)['low_stock_alert_sent']==0
    assert not any('هشدار اتمام موجودی' in p['text'] for _,p in m.messages)
    if success:
        assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':BUYER,'text':'✅ پرداخت کریپتو تایید شد!\n📦 محصول: Mini Stock'})]
        assert [text for _,_,text in m.delivery if 'لینک اشتراک شما' in text]==[f'🔗 لینک اشتراک شما (برای کپی):\n`vless://mini-{i}`' for i in range(qty)]
        assert len(m.photos)==qty and all(token==MAIN_TOKEN and uid==BUYER and data.startswith(b'\x89PNG') for token,uid,data,_,_ in m.photos)
        assert all(uid==BUYER and token==MAIN_TOKEN for token,uid,_ in m.delivery)
        assert m.delivery[-1][2]=='💰 مبلغ کل پرداخت\u200cشده: 180,000 تومان'+(f' ({qty} عدد کانفیگ)' if qty>1 else '')
    else:
        assert [p['chat_id'] for _,p in m.messages]==[9001,9002] and all('موجودی' in p['text'] for _,p in m.messages)
        assert not m.delivery and not m.photos
    first=logs(m);assert len(first)==1 and first[0]['gateway']==GATEWAY and first[0]['txn_id']=='synthetic-inline' and first[0]['verified']==1 and first[0]['status']=='completed'
    state=business(m);m.events.clear();m.messages.clear();m.delivery.clear();m.photos.clear()
    assert invoke(m)=={'status':'already_completed'} and m.error is None and not m.background
    assert m.events==['log_webhook_event'] and business(m)==state and not m.messages and not m.delivery and not m.photos
    assert len(logs(m))==2 and logs(m)[-1]['verified']==1 and logs(m)[-1]['status']=='completed'


def business(m):
    with m.db._get_conn() as c:return {t:[tuple(r) for r in c.execute('SELECT * FROM '+t)] for t in ['orders','configs','users','products']}


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('fault',['log_webhook_event','update_crypto_invoice_status','claim_order','take_unused_configs','approve_order','reward_referrer_if_first_purchase','notify','delivery','release_order_claim'])
def test_inline_fault_persistence_and_fresh_retry(mini,monkeypatch,representation,fault):
    m=mini;prepare(m,monkeypatch,representation,stock=1 if fault=='release_order_claim' else 3);m.fault=fault
    assert invoke(m)==({'status':'ok'} if fault in {'notify','delivery'} else None)
    assert (type(m.error),str(m.error))==((type(None),'None') if fault in {'notify','delivery'} else (RuntimeError,'synthetic inline fault'))
    chain=['log_webhook_event','update_crypto_invoice_status','claim_order','take_unused_configs',*(['release_order_claim'] if fault=='release_order_claim' else ['approve_order','reward_referrer_if_first_purchase'])]
    assert m.events==(chain if fault in {'notify','delivery'} else chain[:chain.index(fault)+1])
    assert len(m.background)==int(fault=='delivery')
    assert all(type(e) is RuntimeError and str(e)=='synthetic paid stock fault' for e in m.background)
    allocated_before=fault in {'approve_order','reward_referrer_if_first_purchase','notify','delivery'}
    assert allocated(m)==([(1,BUYER,None if fault=='approve_order' else m.oid)]*2 if allocated_before else [])
    expected='pending' if fault in {'log_webhook_event','update_crypto_invoice_status','claim_order'} else 'processing' if fault in {'take_unused_configs','approve_order','release_order_claim'} else 'approved'
    assert m.db.get_order(m.oid)['status']==expected
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==(23400 if fault in {'notify','delivery'} else 0)
    assert m.get_invoice(m.iid)['status']==('new' if fault in {'log_webhook_event','update_crypto_invoice_status'} else 'completed')
    assert len(logs(m))==int(fault!='log_webhook_event')
    state=business(m);m.fault=None;m.events.clear();m.messages.clear();m.delivery.clear();m.photos.clear()
    result=invoke(m)
    assert m.error is None and not m.background
    if fault in {'log_webhook_event','update_crypto_invoice_status'}:
        assert result=={'status':'ok'} and m.db.get_order(m.oid)['status']=='approved' and len(allocated(m))==2
    else:
        assert result=={'status':'already_completed'} and business(m)==state and m.events==['log_webhook_event'] and not m.messages and not m.delivery and not m.photos
