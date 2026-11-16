"""T050jj/jk: Astra ledger 1/2 actual catalog and coupon callers.
Synthetic marker projection models the future discriminator; all SQL is real.
These tests require isolation from legacy checkout, not positive composite UI.
"""
import asyncio
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_buy_start import shop, stock_product, BUYER
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, make_state, find_handler
from tests.integration.test_composite_telegram_payment_policies import closure
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

CALLERS=['deeplink','product','increment','decrement','enter','submit','pending']

@pytest.mark.parametrize('caller',CALLERS)
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_catalog_coupon_admission(shop,monkeypatch,caller,representation,kind):
    async def scenario():
        c=shop;pid=stock_product(c,links=5)
        c.db.add_wallet_credit(BUYER,20000)
        code=c.db.create_discount_code('SAVE',fixed_amount=30000)
        other=stock_product(c,links=2)
        get=c.db.get_product
        def read(p):
            row=get(p)
            if row is None:return None
            d=dict(row)
            if p==pid and kind is not None:d['service_kind']=kind
            if p==other:d['service_kind']='composite'
            return as_row(d,representation)
        monkeypatch.setattr(c.db,'get_product',read)
        trace=[]
        for name in ['count_available_configs','get_wallet_credit','get_discount_code_by_id','get_discount_code','compute_discount_amount']:
            orig=getattr(c.db,name)
            def wrap(*a,_n=name,_f=orig,**kw):trace.append(_n);return _f(*a,**kw)
            monkeypatch.setattr(c.db,name,wrap)
        state=make_state(BUYER)
        await state.update_data(pending_discount_code_id=code,pending_discount_code_label='SAVE',discount_product_id=pid,discount_quantity=2)
        await state.set_state('DiscountEntry:waiting_code')
        before_state=await state.get_data();before=dump(c.db)
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER,'ali','Ali'),text='SAVE')
        data={'product':f'prod:{pid}','increment':f'qty_inc:{pid}:2','decrement':f'qty_dec:{pid}:2','enter':f'enter_code:{pid}:2'}.get(caller,'noop')
        call=FakeCallbackQuery(log,msg.from_user,data,msg)
        cb=find_handler(c.router,'callback_query','cb_product')
        async def invoke():
            if caller=='deeplink':return await closure(find_handler(c.router,'message','cmd_start'),'_open_product_from_deeplink')(msg,state,pid)
            if caller=='pending':return await closure(cb,'_apply_pending_discount')(state,200000,pid)
            if caller=='submit':return await find_handler(c.router,'message','process_discount_code')(msg,state)
            name={'product':'cb_product','increment':'cb_qty_inc','decrement':'cb_qty_dec','enter':'cb_enter_code'}[caller]
            return await find_handler(c.router,'callback_query',name)(call,state)
        if kind=='composite':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await invoke()
            assert trace==[], 'composite entered legacy pricing/coupon reads'
            assert log.events==[] and await state.get_data()==before_state
            assert await state.get_state()=='DiscountEntry:waiting_code'
        else:
            result=await invoke()
            if caller=='enter':
                assert await state.get_state()=='DiscountEntry:waiting_code'
                assert await state.get_data()==before_state
                assert trace==[] and len(log.events)==2
            else:
                expected=30000
                assert (await state.get_data())['discount_code_id']==code
                assert (await state.get_data())['discount_amount']==expected
                assert trace.count('compute_discount_amount')==1
                if caller=='pending':assert result==(30000,'SAVE') and log.events==[]
                else:
                    texts=[e.text for e in log.events if e.text]
                    assert any('30,000' in t for t in texts)
                    if caller in ['increment','decrement']:
                        quantity=3 if caller=='increment' else 1
                        from tests._harness.legacy_bot import callback_rows
                        assert any(f'buy_start:{pid}:{quantity}' in row for row in callback_rows(log.events[0].reply_markup))
                if caller=='submit':
                    assert await state.get_state() is None
                    assert (await state.get_data())['pending_discount_code_id'] is None
        assert dump(c.db)==before
    asyncio.run(scenario())
