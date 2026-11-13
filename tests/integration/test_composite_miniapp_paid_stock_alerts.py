"""T050fl/fm: actual generic paid-invoice STOCK completion and scheduled delivery.

Calls the independent helper with a synthetic completed invoice, not upstream
webhook authentication/status settlement. Actual SQL/helper/referral/QR delivery.
"""
import asyncio
import pytest
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,prepare as wallet_prepare,latch,allocated,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump
from admin_panel import config_delivery_web


def prepare(m,mp,representation,kind=None,marker='product',remaining=1,threshold='1',initial=0):
    wallet_prepare(m,mp,representation,kind if marker=='product' else None,remaining,threshold,initial)
    m.db.add_wallet_credit(BUYER,-200000)
    m.oid=m.db.create_order(BUYER,m.pid,180000,quantity=2)
    m.db.set_setting('deliver_individual_configs_enabled','0')
    old=m.db.get_order
    def order(oid,_old=old):
        row=_old(oid)
        if row is None:return None
        d=dict(row)
        if kind is not None and marker=='order' and oid==m.oid:d['service_kind']=kind
        return as_row(d,representation)
    mp.setattr(m.db,'get_order',order)
    m.trace.clear();old=m.db.claim_order
    def claim(*a,**kw):m.trace.append('claim_order');return old(*a,**kw)
    mp.setattr(m.db,'claim_order',claim)
    m.delivery=[];m.photos=[]
    async def send(token,uid,text,*a,**kw):
        m.delivery.append((token,uid,text))
        if m.fault=='delivery' and 'لینک اشتراک شما' in text:raise RuntimeError('synthetic paid stock fault')
        return True
    async def photo(token,uid,data,name,caption):m.photos.append((token,uid,data,name,caption));return True
    mp.setattr(config_delivery_web,'tg_send',send);mp.setattr(config_delivery_web,'tg_send_photo',photo)
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,json):
            m.messages.append((url,json));alert='هشدار اتمام موجودی' in json['text']
            if (m.fault=='send_all' and alert) or (m.fault=='send_first' and alert and json['chat_id']==9001) or (m.fault=='notify' and json['chat_id']==BUYER):raise RuntimeError('synthetic paid stock fault')
    mp.setattr(m.server.aiohttp,'ClientSession',Session)
    # Distinct invoice metadata cannot override the stored order owner/price.
    m.invoice={'id':81,'kind':'order','ref_id':m.oid,'user_id':9999,'amount_toman':7,'status':'completed'}


def invoke(m):
    async def run():
        loop=asyncio.get_running_loop();tasks=[]
        def factory(loop,coro,context=None):
            t=asyncio.Task(coro,loop=loop,context=context);tasks.append(t);return t
        old=loop.get_task_factory();loop.set_task_factory(factory)
        m.main_error=None
        try:
            try:result=await m.server._complete_generic_gateway_payment(m.db,m.auth[2],m.invoice)
            except Exception as error:m.main_error=error;result=None
            m.background_errors=[x for x in await asyncio.gather(*tasks,return_exceptions=True) if isinstance(x,BaseException)]
            return result
        finally:loop.set_task_factory(old)
    result=asyncio.run(run());assert dict(m.db.get_product(m.other))==m.other_before
    return result


def links(m):return [text for token,uid,text in m.delivery if 'لینک اشتراک شما' in text]
def warnings(m):return [p for u,p in m.messages if 'هشدار اتمام موجودی' in p['text']]


def repeat(m):
    state=dump(m.db);m.trace.clear();m.messages.clear();m.delivery.clear();m.photos.clear()
    assert invoke(m) is None and m.main_error is None and not m.background_errors
    assert not m.trace and not m.messages and not m.delivery and not m.photos and dump(m.db)==state


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('remaining,threshold,initial,final,send',[(0,'0',0,1,True),(1,'1',0,1,True),(2,'1',1,0,False),(1,'1',1,1,False),(3,'',0,1,True)])
def test_paid_stock_alert_threshold_repeat(mini,monkeypatch,representation,kind,remaining,threshold,initial,final,send):
    m=mini;prepare(m,monkeypatch,representation,kind,remaining=remaining,threshold=threshold,initial=initial)
    assert invoke(m) is None and m.main_error is None and not m.background_errors
    assert m.trace==['claim_order','take_unused_configs','approve_order','reward_referrer_if_first_purchase','add_wallet_credit','check_low_stock_alert_state']
    o=m.db.get_order(m.oid)
    assert (o['status'],o['user_id'],o['quantity'],o['final_price'])==('approved',BUYER,2,180000)
    assert allocated(m)==[(1,BUYER,m.oid)]*2 and m.db.count_available_configs(m.pid)==remaining and latch(m)==final
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==23400 and m.db.get_user(BUYER)['referral_first_purchase_rewarded']==1
    assert m.messages[0]==(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':BUYER,'text':'✅ پرداخت تایید شد!\n📦 محصول: Mini Stock'})
    assert [p['chat_id'] for p in warnings(m)]==([9001,9002] if send else [])
    text='⚠️ هشدار اتمام موجودی\n\n'+f'📦 محصول «Mini Stock» فقط {remaining} کانفیگ آزاد باقی مانده (آستانه‌ی هشدار: {int(threshold or 3)}).\nلطفاً هرچه زودتر کانفیگ جدید به انبار اضافه کنید.'
    assert all(p['text']==text for p in warnings(m))
    assert links(m)==['🔗 لینک اشتراک شما (برای کپی):\n`vless://mini-0`','🔗 لینک اشتراک شما (برای کپی):\n`vless://mini-1`']
    assert len(m.photos)==2 and all(token==MAIN_TOKEN and uid==BUYER and data.startswith(b'\x89PNG') and 'Mini Stock' in caption for token,uid,data,name,caption in m.photos)
    assert all(token==MAIN_TOKEN and uid==BUYER for token,uid,text in m.delivery)
    assert m.delivery[-1][2]=='💰 مبلغ کل پرداخت\u200cشده: 180,000 تومان (2 عدد کانفیگ)'
    repeat(m)


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['product','order'])
@pytest.mark.parametrize('remaining,initial',[(0,0),(2,1)])
def test_composite_paid_stock_before_claim(mini,monkeypatch,representation,marker,remaining,initial):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,remaining,'1',initial)
    before=dump(m.db)
    for _ in range(2):
        invoke(m)
        assert not m.trace and dump(m.db)==before and not m.messages and not m.delivery and not m.photos,'missing T053 Mini App paid STOCK admission before claim/alert'
        assert isinstance(m.main_error,HTTPException) and m.main_error.status_code==403 and 'composite' in m.main_error.detail.lower(),'missing T053 explicit Mini App paid STOCK refusal'
        assert 'Mini Stock' not in m.main_error.detail and 'vless://' not in m.main_error.detail
        assert not m.background_errors


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('fault',['count','threshold','state','product','admins','send_first','send_all','reward','delivery','notify'])
def test_paid_stock_alert_faults(mini,monkeypatch,representation,fault):
    m=mini;prepare(m,monkeypatch,representation);m.fault=fault
    def fail(*a,**kw):raise RuntimeError('synthetic paid stock fault')
    method={'state':'check_low_stock_alert_state','admins':'list_admins','reward':'reward_referrer_if_first_purchase','count':'count_available_configs'}.get(fault)
    if method:monkeypatch.setattr(m.db,method,fail)
    if fault=='product':
        old=m.db.get_product
        def product(pid):return fail() if pid==m.pid and latch(m) else old(pid)
        monkeypatch.setattr(m.db,'get_product',product)
    if fault=='threshold':
        old=m.db.get_setting
        def setting(key,*a):return fail() if key=='low_stock_threshold' else old(key,*a)
        monkeypatch.setattr(m.db,'get_setting',setting)
    invoke(m)
    fatal=fault in {'state','product','admins','reward'}
    assert (type(m.main_error),str(m.main_error))==((RuntimeError,'synthetic paid stock fault') if fatal else (type(None),'None'))
    assert len(m.background_errors)==int(fault=='delivery') and all(type(e) is RuntimeError and str(e)=='synthetic paid stock fault' for e in m.background_errors)
    assert m.db.get_order(m.oid)['status']=='approved' and allocated(m)==[(1,BUYER,m.oid)]*2
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==(0 if fault=='reward' else 23400)
    assert latch(m)==int(fault not in {'count','threshold','state','reward'})
    assert len(links(m))==(0 if fault=='reward' else 1 if fault=='delivery' else 2)
    assert [p['chat_id'] for p in warnings(m)]==([9001,9002] if fault in {'send_first','send_all','delivery','notify'} else [])
    assert len(m.photos)==(0 if fault=='reward' else 1 if fault=='delivery' else 2)
    repeat(m)
