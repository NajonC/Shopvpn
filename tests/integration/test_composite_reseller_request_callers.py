"""T050jx/jy original Astra #15/#16; real request SQL/callers, synthetic invoices."""
import asyncio
import inspect
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.characterization.test_buy_start import shop,BUYER,OWNER
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,FakeFile,RecordingBot,TelegramLog,make_state,find_handler,callback_rows
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump


def products(shop,monkeypatch,kind,representation):
    db=shop.db;pid=db.add_product(shop.category_id,'Selected supply',100000)
    other=db.add_product(shop.category_id,'Unrelated composite',80000);allowed=db.add_product(shop.category_id,'Allowed legacy',70000)
    with db._get_conn() as conn:conn.execute('UPDATE products SET is_auto_provision=1')
    get=db.get_product;allp=db.get_all_products
    def project(row):
        d=dict(row)
        if d['id']==pid and kind in ('legacy','composite','composite_product'):d['service_kind']='composite' if kind.startswith('composite') else 'legacy'
        if d['id']==other:d['service_kind']='composite'
        return as_row(d,representation)
    monkeypatch.setattr(db,'get_product',lambda p:project(get(p)))
    monkeypatch.setattr(db,'get_all_products',lambda *a,**kw:[project(r) for r in allp(*a,**kw)])
    return db,pid,other,allowed


def helper(shop,name):
    entry='reseller_request_supply_model' if name=='_resreq_ask_supply_product' else 'reseller_request_supply_qty'
    return inspect.getclosurevars(find_handler(shop.router,'callback_query' if entry.endswith('model') else 'message',entry)).nonlocals[name]

@pytest.mark.parametrize('entry',['ask','ask_only','product','qty','finalize'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_supply_request_selection(shop,monkeypatch,entry,representation,kind):
    db,pid,other,allowed=products(shop,monkeypatch,kind,representation)
    if entry=='ask_only':monkeypatch.setattr(db,'get_reseller_fixed_products',lambda:[db.get_product(pid)])
    before=dump(db)
    async def scenario():
        log=TelegramLog();bot=RecordingBot(log);msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER),text='3');msg.bot=bot
        call=FakeCallbackQuery(log,msg.from_user,f'resreq_supplyprod:{pid}',msg)
        state=make_state(BUYER);await state.set_state('preserved')
        initial={'resreq_supply_model':'fixed_product','resreq_supply_product_id':pid,'resreq_supply_product_name':'Selected supply','resreq_supply_qty':2 if entry=='qty' else 3,'resreq_volume':0,'resreq_text':'Synthetic request','resreq_bot_choice':'none'}
        await state.update_data(**initial)
        fn=helper(shop,'_resreq_ask_supply_product') if entry.startswith('ask') else helper(shop,'_resreq_finalize') if entry=='finalize' else find_handler(shop.router,'callback_query' if entry=='product' else 'message','reseller_request_supply_product' if entry=='product' else 'reseller_request_supply_qty')
        if kind=='composite' and entry!='ask':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await fn(call if entry=='product' else msg,state)
            assert dump(db)==before and not log.events and await state.get_data()==initial and await state.get_state()=='preserved'
            return
        await fn(call if entry=='product' else msg,state)
        if entry.startswith('ask'):
            buttons=[b.callback_data for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row]
            assert (f'resreq_supplyprod:{pid}' in buttons)==(kind!='composite'),'selected supply button admission'
            assert f'resreq_supplyprod:{other}' not in buttons,'unrelated composite request button exposed'
            if entry=='ask':assert f'resreq_supplyprod:{allowed}' in buttons,'valid legacy supply choice hidden'
            assert str(await state.get_state()).endswith(':waiting_supply_product') and dump(db)==before
        elif entry=='product':
            assert str(await state.get_state()).endswith(':waiting_supply_qty') and (await state.get_data())['resreq_supply_product_id']==pid
            assert any('Selected supply' in (e.text or '') for e in log.events) and dump(db)==before
        else:
            requests=db.list_reseller_requests()
            assert len(requests)==1
            req=requests[0]
            assert (req['user_id'],req['supply_model'],req['supply_product_id'],req['supply_qty'],req['volume_gb'],req['request_text'],req['bot_choice'],req['status'])==(BUYER,'fixed_product',pid,3,0,'Synthetic request','none','pending_review')
            assert await state.get_state() is None and await state.get_data()=={}
            admin=[e for e in log.events if e.kind=='send_message' and e.chat_id==OWNER]
            assert len(admin)==1 and 'Selected supply × 3' in admin[0].text and 'Synthetic request' in admin[0].text
            assert callback_rows(admin[0].reply_markup) and any('ثبت شد' in (e.text or '') for e in log.events)
    asyncio.run(scenario())


def request(shop,monkeypatch,kind,representation,model='fixed_product'):
    db,pid,other,allowed=products(shop,monkeypatch,kind,representation)
    rid=db.create_reseller_request(BUYER,0 if model in ('fixed_product','commission') else 10,'Synthetic request',0,model,pid if model=='fixed_product' else None,3 if model=='fixed_product' else None,bot_choice='none')
    db.set_reseller_request_status(rid,'awaiting_payment',price_toman=120000,payment_method='card')
    original=db.get_reseller_request;opened=db.get_open_reseller_request
    def project(row):
        if row is None:return None
        d=dict(row)
        if kind=='composite_request':d['service_kind']='composite'
        elif kind=='legacy':d['service_kind']='legacy'
        return as_row(d,representation)
    monkeypatch.setattr(db,'get_reseller_request',lambda i:project(original(i)))
    monkeypatch.setattr(db,'get_open_reseller_request',lambda u:project(opened(u)))
    return db,rid,pid

METHODS=['card','card_auto','abangateway','blupal','noapay','crypto','custom:plain','custom:phone','zarinpal']

def payment_scenario(shop,monkeypatch,kind,representation,entry,method='card',model='fixed_product',media='photo'):
    db,rid,pid=request(shop,monkeypatch,kind,representation,model)
    for k,v in {'miniapp_tenant_id':'synthetic-tenant','card_number':'SYNTHETIC-CARD','card_holder':'Synthetic Holder'}.items():db.set_setting(k,v)
    monkeypatch.setattr(db,'get_effective_reseller_payment_methods',lambda req:METHODS)
    monkeypatch.setattr(db,'get_payment_methods_catalog',lambda *a:[{'key':m,'min_amount':1} for m in METHODS])
    monkeypatch.setattr(handlers_user.custom_gateway_payment,'gateway_requires_phone',lambda db,key:key=='phone')
    effects=[];inv={'payment_url':'https://invoice.example.invalid/pay','invoice_url':'https://invoice.example.invalid/pay','amount_toman':120007,'card_number':'SYNTHETIC-AUTO','card_holder':'Auto Holder'}
    def capture(gateway,args,kw):effects.append((gateway,args,kw));return inv
    for gateway in ['abangateway','blupal','noapay','crypto','custom_gateway','extra_gateway']:
        async def invoice(*args,_gateway=gateway,**kw):return capture(_gateway,args,kw)
        monkeypatch.setattr(getattr(handlers_user,gateway+'_payment'),'create_invoice_for',invoice)
    monkeypatch.setattr(handlers_user.card_to_card_payment,'create_invoice',lambda *a,**kw:capture('card_auto',a,kw))
    async def present(message,bot,key,invoice,domain,label,amount):
        effects.append(('present',key,invoice,domain,label,amount));await message.answer('synthetic extra invoice',reply_markup=None)
    monkeypatch.setattr(handlers_user.extra_gateway_user,'present_invoice',present)
    before=dump(db)
    async def scenario():
        log=TelegramLog();bot=RecordingBot(log);msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER),text='09123456789',photo=[FakeFile('small'),FakeFile('synthetic-photo')] if media=='photo' else None,document=FakeFile('synthetic-document') if media=='document' else None)
        state=make_state(BUYER)
        initial={'keep':7}
        if entry=='phone':initial.update(resreq_payment_id=rid,resreq_payment_method='custom:phone');await state.set_state('ResellerRequestFlow:waiting_payment_phone')
        elif entry=='choose':await state.set_state('preserved')
        await state.update_data(**initial);initial_state=await state.get_state()
        call=FakeCallbackQuery(log,msg.from_user,'respay:'+method,msg)
        async def send(chat_id,file_id,caption=None,**kw):
            row=db.get_reseller_request(rid);effects.append(('receipt',chat_id,file_id,row['receipt_file_id'],row['receipt_type'],row['status']))
            return await getattr(RecordingBot(log),'send_'+media)(chat_id,file_id,caption=caption,**kw)
        setattr(bot,'send_'+media,send)
        fn=find_handler(shop.router,'callback_query' if entry=='choose' else 'message','reseller_request_choose_payment' if entry=='choose' else 'reseller_request_payment_phone' if entry=='phone' else 'reseller_request_receipt_catch')
        args=(call,state,bot) if entry=='choose' else (msg,state) if entry=='phone' else (msg,state,bot)
        if isinstance(kind,str) and kind.startswith('composite'):
            with pytest.raises(ValueError,match='^composite_unsupported$'):await fn(*args)
            assert dump(db)==before and not effects and not log.events,'composite request effects before refusal'
            assert await state.get_data()==initial and await state.get_state()==initial_state
            return
        await fn(*args)
        row=db.get_reseller_request(rid);label=f'هزینه نمایندگی #{rid}'
        if entry=='receipt':
            assert effects==[('receipt',OWNER,'synthetic-'+media,'synthetic-'+media,media,'awaiting_payment_review')]
            assert (row['receipt_file_id'],row['receipt_type'],row['status'])==('synthetic-'+media,media,'awaiting_payment_review')
            admin=[e for e in log.events if e.chat_id==OWNER];assert len(admin)==1
            assert admin[0].text==f'💳 رسید پرداخت درخواست نمایندگی #{rid}\n👤 کاربر: {BUYER}\n💰 مبلغ: 120,000 تومان'
            assert callback_rows(admin[0].reply_markup)==[[f'resreq_payok:{rid}'],[f'resreq_payreject:{rid}']]
            assert await state.get_state() is None and await state.get_data()==initial
        elif entry=='phone':
            assert effects==[('custom_gateway',(db,'synthetic-tenant',BUYER,'phone','reseller_request',rid,120000,label),{'customer_phone':'09123456789'})]
            assert dump(db)==before and await state.get_state() is None and await state.get_data()=={}
        else:
            assert row['payment_method']==method and row['status']=='awaiting_payment' and row['price_toman']==120000
            if method=='card':assert not effects and any('SYNTHETIC-CARD' in (e.text or '') and '120,000' in e.text for e in log.events)
            elif method=='custom:phone':
                assert not effects and str(await state.get_state()).endswith(':waiting_payment_phone')
                assert await state.get_data()=={**initial,'resreq_payment_id':rid,'resreq_payment_method':method}
            elif method=='card_auto':
                assert effects==[('card_auto',(db,'reseller_request',rid,BUYER,120000),{})]
                assert any('120,007' in (e.text or '') and 'SYNTHETIC-AUTO' in e.text for e in log.events)
            else:
                gateway='custom_gateway' if method.startswith('custom:') else 'extra_gateway' if method=='zarinpal' else method
                args=(db,'synthetic-tenant',BUYER,*(['plain'] if method.startswith('custom:') else ['zarinpal'] if method=='zarinpal' else []),'reseller_request',rid,120000,label)
                assert effects[0]==(gateway,args,{})
                if method=='zarinpal':assert effects[1:]==[('present','zarinpal',inv,'reseller_request',label,120000)]
            if method!='custom:phone':assert await state.get_state()==initial_state and await state.get_data()==initial
        if entry=='phone' or entry=='choose' and method not in ('card','card_auto','custom:phone','zarinpal'):
            urls=[b.url for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for rr in e.reply_markup.inline_keyboard for b in rr]
            assert 'https://invoice.example.invalid/pay' in urls
    asyncio.run(scenario())

@pytest.mark.parametrize('method',METHODS)
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite_product','composite_request'])
def test_request_payment(shop,monkeypatch,kind,representation,method):payment_scenario(shop,monkeypatch,kind,representation,'choose',method)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite_product','composite_request'])
def test_request_phone(shop,monkeypatch,kind,representation):payment_scenario(shop,monkeypatch,kind,representation,'phone')

@pytest.mark.parametrize('media',['photo','document'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite_product','composite_request'])
def test_request_receipt(shop,monkeypatch,kind,representation,media):payment_scenario(shop,monkeypatch,kind,representation,'receipt',media=media)

@pytest.mark.parametrize('entry',['choose','phone','receipt'])
@pytest.mark.parametrize('model',['volume_credit','commission'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_nonfixed_requests_remain_allowed(shop,monkeypatch,entry,model,representation):payment_scenario(shop,monkeypatch,None,representation,entry,model=model)
