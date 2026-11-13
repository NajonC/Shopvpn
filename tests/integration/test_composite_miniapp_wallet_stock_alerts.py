"""T050fj/fk: real wallet-paid Mini App checkout and inline stock alert effects.

Direct route invocation supplies already-verified tenant auth; signature/auth-write
coverage stays in T050h. Only Telegram HTTP transport and additive kind rows fake.
"""
import asyncio
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini, _shop, MAIN_TOKEN
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
from stock_alerts import check_and_notify_low_stock

BUYER=5101
REF=5102

def prepare(m,mp,representation,kind=None,remaining=1,threshold='1',initial=0):
    db=m.main;m.db=db
    db.add_or_update_user(BUYER,'buyer','Buyer');db.add_or_update_user(REF,'ref','Ref')
    db.set_referred_by(BUYER,REF);db.set_setting('referral_percent','13')
    db.add_wallet_credit(BUYER,200777)
    m.pid=_shop(db,'Mini Stock',100000,[f'vless://mini-{i}' for i in range(remaining+2)])
    m.other=_shop(db,'Other',3,['vless://other']);m.other_before=dict(db.get_product(m.other))
    db.set_setting('low_stock_threshold',threshold);db.add_admin(9002)
    with db._get_conn() as c:c.execute('UPDATE products SET low_stock_alert_sent=? WHERE id=?',(initial,m.pid))
    old=db.get_product
    def product(pid,_old=old):
        row=_old(pid)
        if row is None:return None
        d=dict(row)
        if kind is not None and pid==m.pid:d['service_kind']=kind
        return as_row(d,representation)
    mp.setattr(db,'get_product',product)
    mp.setattr(m.server,'check_and_notify_low_stock',check_and_notify_low_stock)
    m.messages=[];m.fault=None;m.trace=[]
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,json):
            m.messages.append((url,json))
            if m.fault=='send_all' or m.fault=='send_first' and json['chat_id']==9001:raise RuntimeError('synthetic mini stock fault')
    mp.setattr(m.server.aiohttp,'ClientSession',Session)
    for name in ['add_wallet_credit','create_order','take_unused_configs','approve_order','check_low_stock_alert_state','reward_referrer_if_first_purchase','reject_order']:
        old=getattr(db,name)
        def wrapped(*a,_name=name,_old=old,**kw):m.trace.append(_name);return _old(*a,**kw)
        mp.setattr(db,name,wrapped)
    m.auth=(BUYER,db,SimpleNamespace(bot_token=MAIN_TOKEN,tenant_id=""))


def invoke(m):
    return asyncio.run(m.server.api_create_order(m.server.OrderCreate(product_id=m.pid,quantity=2),auth=m.auth))


def success(m):
    try:return invoke(m)
    except HTTPException as error:
        raise AssertionError(f'legacy funded STOCK checkout must succeed, got HTTP{error.status_code}: {error.detail}') from error


def latch(m):
    with m.db._get_conn() as c:return c.execute('SELECT low_stock_alert_sent FROM products WHERE id=?',(m.pid,)).fetchone()[0]


def allocated(m):
    with m.db._get_conn() as c:return [tuple(r) for r in c.execute('SELECT is_used,assigned_user_id,order_id FROM configs WHERE product_id=? AND is_used=1',(m.pid,))]


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('remaining,threshold,initial,final,send',[(0,'0',0,1,True),(1,'1',0,1,True),(2,'1',1,0,False),(1,'1',1,1,False),(3,'',0,1,True)])
def test_wallet_stock_alert_threshold(mini,monkeypatch,representation,kind,remaining,threshold,initial,final,send):
    m=mini;prepare(m,monkeypatch,representation,kind,remaining,threshold,initial)
    result=success(m)
    assert result=={'status':'approved','order_id':1,'link':'vless://mini-0','links':['vless://mini-0','vless://mini-1'],'expires_at':m.db.get_order_configs(1)[0]['expires_at']}
    from datetime import datetime, timedelta
    with m.db._get_conn() as conn:r=conn.execute('SELECT assigned_at,expires_at FROM configs WHERE id=1').fetchone()
    assert datetime.fromisoformat(r['expires_at'])-datetime.fromisoformat(r['assigned_at'])==timedelta(days=30)
    assert m.trace==['add_wallet_credit','create_order','take_unused_configs','approve_order','check_low_stock_alert_state','reward_referrer_if_first_purchase','add_wallet_credit']
    o=m.db.get_order(1)
    assert (o['user_id'],o['quantity'],o['wallet_used'],o['final_price'],o['status'])==(BUYER,2,200000,0,'approved')
    assert allocated(m)==[(1,BUYER,1)]*2 and m.db.count_available_configs(m.pid)==remaining
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==26000
    assert m.db.get_user(BUYER)['referral_first_purchase_rewarded']==1 and latch(m)==final
    assert [p['chat_id'] for u,p in m.messages]==([9001,9002] if send else [])
    text='⚠️ هشدار اتمام موجودی\n\n'+f'📦 محصول «Mini Stock» فقط {remaining} کانفیگ آزاد باقی مانده (آستانه‌ی هشدار: {int(threshold or 3)}).\nلطفاً هرچه زودتر کانفیگ جدید به انبار اضافه کنید.'
    assert all(u==f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage' and p['text']==text for u,p in m.messages)
    assert dict(m.db.get_product(m.other))==m.other_before
    # Checkout has no retry identity: a second request is a fresh pending purchase
    # when sufficient stock remains, otherwise stock validation refuses it.
    m.trace.clear();m.messages.clear()
    if remaining<2:
        before=dump(m.db)
        with pytest.raises(HTTPException) as e:invoke(m)
        assert e.value.status_code==400 and not m.trace and dump(m.db)==before
    else:
        result=invoke(m)
        assert result['status']=='pending_payment' and result['order_id']==2 and result['final_price']==199223
        assert m.db.get_wallet_credit(BUYER)==0 and m.db.get_wallet_credit(REF)==26000
        assert len(allocated(m))==2 and not m.messages


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('remaining,initial',[(0,0),(2,1)])
def test_composite_wallet_stock_before_debit(mini,monkeypatch,representation,remaining,initial):
    m=mini;prepare(m,monkeypatch,representation,'composite',remaining,'1',initial)
    before=dump(m.db)
    for _ in range(2):
        try:result=invoke(m)
        except HTTPException as e:result={'detail':e.detail};code=e.status_code
        else:code=200
        assert not m.trace and dump(m.db)==before and not m.messages,'missing T053 Mini App wallet STOCK admission before debit/alert'
        assert code==403 and 'composite' in str(result).lower(),'missing T053 explicit Mini App wallet STOCK refusal'
        assert 'Mini Stock' not in str(result) and 'vless://' not in str(result)


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('fault',['count','threshold','state','product','admins','send_first','send_all','reward','configs'])
def test_wallet_stock_alert_faults(mini,monkeypatch,representation,fault):
    m=mini;prepare(m,monkeypatch,representation);m.fault=fault
    def fail(*a,**kw):raise RuntimeError('synthetic mini stock fault')
    method={'state':'check_low_stock_alert_state','admins':'list_admins','reward':'reward_referrer_if_first_purchase','configs':'get_order_configs'}.get(fault)
    if method:monkeypatch.setattr(m.db,method,fail)
    if fault in {'count','product'}:
        name='count_available_configs' if fault=='count' else 'get_product';old=getattr(m.db,name)
        def read(pid,*a):
            if pid==m.pid and len(allocated(m))==2:return fail()
            return old(pid,*a)
        monkeypatch.setattr(m.db,name,read)
    if fault=='threshold':
        old=m.db.get_setting
        def setting(key,*a):return fail() if key=='low_stock_threshold' else old(key,*a)
        monkeypatch.setattr(m.db,'get_setting',setting)
    fatal=fault in {'state','product','admins','reward','configs'}
    if fatal:
        with pytest.raises(HTTPException) as e:invoke(m)
        assert e.value.status_code==500 and 'بازگردانده شد' in e.value.detail
        assert m.trace[-1]=='reject_order'
    else:assert success(m)['status']=='approved'
    assert m.db.get_order(1)['status']=='approved' and allocated(m)==[(1,BUYER,1)]*2
    assert m.db.get_wallet_credit(BUYER)==777 # approved orders cannot be refunded by reject_order
    assert m.db.get_wallet_credit(REF)==(26000 if not fatal or fault=='configs' else 0)
    assert latch(m)==int(fault not in {'count','threshold','state'})
    assert [p['chat_id'] for u,p in m.messages]==([9001,9002] if fault in {'send_first','send_all','reward','configs'} else [])
    assert dict(m.db.get_product(m.other))==m.other_before
