"""T050jp/jq: independent provider result interfaces and initial/resumed phone entry.
Actual registered handlers, policy, FSM, presentation helpers and SQL lookup.
Invoice helper result is synthetic; accepted helpers retain protocol evidence.
"""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.characterization.test_buy_start import shop, stock_product, BUYER
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, make_state, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

SCENARIOS=['abangateway','blupal','noapay','custom_direct','custom_prompt','custom_resume']
@pytest.mark.parametrize('entry',SCENARIOS)
@pytest.mark.parametrize('locus',['order','product'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_order_gateway_phone_entry(shop,monkeypatch,entry,locus,representation,kind):
    async def scenario():
        c=shop;pid=stock_product(c,links=3);other=c.db.add_product(c.category_id,'Unrelated',50000)
        oid=c.db.create_order(BUYER,pid,200000,wallet_used=30000,discount_amount=10000,quantity=2)
        c.db.set_setting('miniapp_tenant_id','synthetic-main')
        gid=c.db.create_custom_gateway('synthetic','Synthetic Gateway',{'require_customer_phone':entry!='custom_direct'},enabled=True)
        # Pre-existing synthetic result row exercises actual caller lookup and numeric ID.
        iid=None
        if entry in SCENARIOS[:3]:
            create=getattr(c.db,'create_'+entry+'_invoice')
            create('decoy','order',999,BUYER,1,1)
            iid=create('selected','order',oid,BUYER,160000,1600000)
        before=dump(c.db)
        for name,target in [('get_order','order'),('get_product','product')]:
            original=getattr(c.db,name)
            def get(key,_f=original,_target=target):
                row=_f(key)
                if row is None:return None
                d=dict(row)
                if _target==locus and key==(oid if locus=='order' else pid) and kind is not None:d['service_kind']=kind
                if _target=='product' and key==other:d['service_kind']='composite'
                return as_row(d,representation)
            monkeypatch.setattr(c.db,name,get)
        invoices=[]
        async def invoice(db,*a,**kw):
            invoices.append((db is c.db,a,kw))
            if entry.startswith('custom'):return {'invoice_url':'https://pay.example.invalid/custom'}
            return {('invoice_token' if entry=='noapay' else 'invoice_id'):'selected','payment_url':'https://pay.example.invalid/'+entry}
        module=getattr(handlers_user,entry+'_payment') if not entry.startswith('custom') else handlers_user.custom_gateway_payment
        monkeypatch.setattr(module,'create_invoice_for',invoice)
        state=make_state(BUYER);await state.update_data(order_id=oid,retained='yes')
        if entry=='custom_resume':await state.update_data(customgw_gateway_id=gid)
        initial='BuyFlow:waiting_customgw_phone' if entry=='custom_resume' else 'BuyFlow:waiting_receipt'
        await state.set_state(initial);original_state=await state.get_data()
        transitions=[];set_state=state.set_state
        async def tracked(value):transitions.append(value.state if hasattr(value,'state') else value);await set_state(value)
        monkeypatch.setattr(state,'set_state',tracked)
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER,'ali','Ali'))
        msg.contact=SimpleNamespace(user_id=BUYER,phone_number='+15550000001')
        call=FakeCallbackQuery(log,msg.from_user,f'pay_customgw:{gid}' if entry.startswith('custom') else 'pay_'+entry,msg)
        async def invoke():
            if entry=='custom_resume':return await find_handler(c.router,'message','receive_customgw_phone_order')(msg,state)
            return await find_handler(c.router,'callback_query','cb_pay_customgw_order' if entry.startswith('custom') else 'cb_pay_'+entry+'_order')(call,state)
        if kind=='composite':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await invoke()
            assert not invoices and not log.events and not transitions,'invoice/publication/FSM before admission'
            assert await state.get_data()==original_state and await state.get_state()==initial
        else:
            await invoke()
            buttons=[b for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row]
            text='\n'.join(e.text or '' for e in log.events)
            if entry=='custom_prompt':
                assert not invoices and transitions==['BuyFlow:waiting_customgw_phone']
                assert await state.get_state()=='BuyFlow:waiting_customgw_phone'
                assert await state.get_data()==dict(original_state,customgw_gateway_id=gid)
                assert 'Synthetic Gateway' in text and 'شماره' in text
                assert any(getattr(b,'request_contact',False) for e in log.events if e.reply_markup and hasattr(e.reply_markup,'keyboard') for row in e.reply_markup.keyboard for b in row)
            else:
                args=('synthetic-main',BUYER,*(['synthetic'] if entry.startswith('custom') else []),'order',oid,160000)
                kw={'order_name':f'سفارش #{oid} - Stock 30d'}
                if entry.startswith('custom'):kw['customer_phone']='+15550000001' if entry=='custom_resume' else None
                assert invoices==[(True,args,kw)]
                assert any(b.url=='https://pay.example.invalid/'+('custom' if entry.startswith('custom') else entry) for b in buttons)
                if not entry.startswith('custom'):assert any(b.callback_data==f"check_{'aban' if entry=='abangateway' else entry}:{iid}" for b in buttons)
                assert await state.get_data()==original_state and await state.get_state()=='BuyFlow:waiting_receipt'
                assert transitions==(['BuyFlow:waiting_receipt'] if entry=='custom_resume' else [])
        assert dump(c.db)==before
    asyncio.run(scenario())
