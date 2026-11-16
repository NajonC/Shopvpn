"""T050jn/jo: actual ordinary manual/automatic card and crypto entry.
Manual details remain permitted (FR005/FR014); legacy invoice execution is isolated.
Only invoice transport/reservation result is synthetic, not the caller or policy.
"""
import asyncio
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.characterization.test_buy_start import shop, stock_product, BUYER
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, make_state, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

@pytest.mark.parametrize('method',['card2card','card_auto','crypto'])
@pytest.mark.parametrize('locus',['order','product'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_order_card_crypto_entry(shop,monkeypatch,method,locus,representation,kind):
    async def scenario():
        c=shop;pid=stock_product(c,links=3)
        other=c.db.add_product(c.category_id,'Unrelated',50000)
        oid=c.db.create_order(BUYER,pid,200000,wallet_used=30000,discount_amount=10000,quantity=2)
        c.db.set_setting('card_to_card_enabled','1');c.db.set_setting('card_to_card_auto_enabled','1')
        c.db.set_setting('card_number','SYNTHETIC-CARD');c.db.set_setting('card_holder','Synthetic Holder')
        c.db.set_setting('miniapp_tenant_id','synthetic-main')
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
        def card(db,*a,**kw):
            invoices.append((db is c.db,a,kw))
            return dict(amount_toman=160007,amount_rial=1600070,card_number='AUTO-CARD',card_holder='Auto Holder',invoice_id='auto-id')
        async def crypto(db,*a,**kw):
            invoices.append((db is c.db,a,kw));return {'invoice_url':'https://pay.example.invalid/crypto'}
        monkeypatch.setattr(handlers_user.card_to_card_payment,'create_invoice',card)
        monkeypatch.setattr(handlers_user.crypto_payment,'create_invoice_for',crypto)
        state=make_state(BUYER);await state.update_data(order_id=oid,retained='yes');await state.set_state('BuyFlow:waiting_receipt')
        original_state=await state.get_data()
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER,'ali','Ali'))
        call=FakeCallbackQuery(log,msg.from_user,'pay_'+method,msg)
        async def invoke():await find_handler(c.router,'callback_query','cb_pay_'+method+'_order')(call,state)
        if kind=='composite' and method!='card2card':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await invoke()
            assert not invoices and not log.events,'invoice or publication before admission'
        else:
            await invoke()
            text='\n'.join(e.text or '' for e in log.events)
            if method=='card2card':
                assert not invoices and 'SYNTHETIC-CARD' in text and 'Synthetic Holder' in text
                assert '`160000`' in text and '`1600000`' in text
                assert '🔢 تعداد: 2' in text and '10,000' in text and '30,000' in text
            elif method=='card_auto':
                assert invoices==[(True,('order',oid,BUYER,160000),{})]
                assert 'AUTO-CARD' in text and '`160007`' in text and '`1600070`' in text
                assert '🔢 تعداد: 2' in text and '10,000' in text and '30,000' in text
                assert any(b.callback_data=='check_c2c:auto-id' for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row)
            else:
                assert invoices==[(True,('synthetic-main',BUYER,'order',oid,160000),{'order_name':f'سفارش #{oid} - Stock 30d'})]
                assert any(b.url=='https://pay.example.invalid/crypto' for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row)
        assert dump(c.db)==before
        assert await state.get_data()==original_state and await state.get_state()=='BuyFlow:waiting_receipt'
    asyncio.run(scenario())
