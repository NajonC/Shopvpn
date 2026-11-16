"""T050jr/js original Astra #9/#10: real cancellation SQL and trial callers.
Markers are projected at selected-row reads; remote and Telegram are synthetic.
"""
import asyncio
import inspect
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.characterization.test_buy_start import shop, stock_product, BUYER
from tests.characterization.test_free_test_flow import shop as trial_shop, panel, remote, one_hour, user_message, test_used as used
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, make_state, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

@pytest.mark.parametrize('entry',['cb_cancel_flow','cancel_customgw_phone_order','cancel_customgw_phone_renewal'])
@pytest.mark.parametrize('locus',['order','product'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_cancellation(shop,monkeypatch,entry,locus,representation,kind):
    async def scenario():
        db=shop.db;pid=stock_product(shop,links=2)
        cid=db.create_discount_code('SAVE',fixed_amount=10000);db.increment_discount_usage(cid)
        oid=db.create_order(BUYER,pid,100000,wallet_used=30000,discount_code_id=cid,discount_amount=10000)
        other=db.add_product(shop.category_id,'Unrelated',50000)
        for name,target in [('get_order','order'),('get_product','product')]:
            original=getattr(db,name)
            def get(key,_f=original,_t=target):
                row=_f(key)
                if row is None:return None
                d=dict(row)
                if _t==locus and key==(oid if locus=='order' else pid) and kind is not None:d['service_kind']=kind
                if _t=='product' and key==other:d['service_kind']='composite'
                return as_row(d,representation)
            monkeypatch.setattr(db,name,get)
        before=dump(db);wallet=db.get_wallet_credit(BUYER)
        state=make_state(BUYER);await state.update_data(order_id=oid,keep='yes');await state.set_state('retained')
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER),text='❌ انصراف')
        call=FakeCallbackQuery(log,msg.from_user,'cancel_flow',msg)
        async def invoke():return await find_handler(shop.router,'callback_query' if entry=='cb_cancel_flow' else 'message',entry)(call if entry=='cb_cancel_flow' else msg,state)
        if kind=='composite':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await invoke()
            assert dump(db)==before and not log.events
            assert await state.get_state()=='retained' and await state.get_data()=={'order_id':oid,'keep':'yes'}
        else:
            await invoke()
            assert db.get_order(oid)['status']=='rejected'
            assert db.get_wallet_credit(BUYER)==wallet+30000
            with db._get_conn() as conn:assert conn.execute('SELECT used_count FROM discount_codes WHERE id=?',(cid,)).fetchone()[0]==0
            assert await state.get_state() is None and await state.get_data()=={}
            assert any(e.text=='عملیات لغو شد.' for e in log.events)
    asyncio.run(scenario())

@pytest.mark.parametrize('entry',['one','pick','direct','menu'])
@pytest.mark.parametrize('main',[True,False])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_trial_entry(trial_shop,panel,remote,monkeypatch,entry,main,representation,kind):
    c=trial_shop;db=c.db;pid=one_hour(c)
    if entry=='menu':db.create_test_config_plan('Second','two',c.server_id,1024,24)
    # Unselected composite plan is inactive, so it cannot justify a blanket ban.
    other=db.create_test_config_plan('Unrelated','other',c.server_id,256,2);db.update_test_config_plan(other,is_active=0)
    def project(row):
        d=dict(row)
        if d['id']==pid and kind is not None:d['service_kind']=kind
        if d['id']==other:d['service_kind']='composite'
        return as_row(d,representation)
    get=db.get_test_config_plan;getall=db.get_test_config_plans
    monkeypatch.setattr(db,'get_test_config_plan',lambda key:project(get(key)))
    monkeypatch.setattr(db,'get_test_config_plans',lambda *a,**kw:[project(r) for r in getall(*a,**kw)])
    router=handlers_user.create_user_router(db,is_main_bot=main)
    calls=[]
    async def limited(database,plan,user_id):
        calls.append((database is db,plan['id'],user_id,used(c,user_id)))
        return {'subscription_url':'https://sub.example.invalid/reseller-test-1'}
    monkeypatch.setattr(handlers_user,'provision_test_config',limited)
    db.set_setting('deliver_individual_configs_enabled','0')
    before=dump(db)
    async def scenario():
        log=TelegramLog();msg=user_message(log)
        cb=find_handler(router,'callback_query','cb_user_test_plan_pick')
        async def invoke():
            if entry in ('one','menu'):return await find_handler(router,'message','get_test_config')(msg)
            if entry=='direct':return await inspect.getclosurevars(cb).nonlocals['_deliver_test_plan'](msg,db.get_test_config_plan(pid))
            return await cb(FakeCallbackQuery(log,msg.from_user,f'user_test_plan:{pid}',msg))
        if kind=='composite' and entry=='menu':
            await invoke()
            buttons=[b.callback_data for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row]
            assert f'user_test_plan:{pid}' not in buttons, 'composite trial legacy action exposed'
            assert f'user_test_plan:{pid+1}' in buttons
            assert dump(db)==before and not panel.calls and not calls
        elif kind=='composite':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await invoke()
            assert dump(db)==before and not panel.calls and not calls and not log.events
        else:
            await invoke()
            if entry=='menu':
                assert dump(db)==before and not panel.calls and not calls
                assert any(b.callback_data==f'user_test_plan:{pid}' for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row)
            else:
                assert used(c,BUYER)==1
                if main:
                    assert len(panel.calls)==1 and panel.calls[0][0]==c.server_id and panel.calls[0][2:]==(0.5,1/24)
                    with db._get_conn() as conn:
                        row=conn.execute("SELECT user_id,product_id,source,subscription_url FROM custom_configs").fetchone()
                    assert tuple(row)==(BUYER,pid,'test','https://sub.example.invalid/test-1')
                    assert not calls
                else:assert calls==[(True,pid,BUYER,1)] and not panel.calls
                assert any(('https://sub.example.invalid/test-1' if main else 'https://sub.example.invalid/reseller-test-1') in (e.text or '') for e in log.events)
                assert not remote.fetched
    asyncio.run(scenario())
