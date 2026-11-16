"""T050jl/jm: Astra #3 ordinary checkout + #4 naming admission.
Actual registered callers, SQL and effects; only remote provisioning is synthetic.
"""
import asyncio
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.characterization.test_buy_start import shop, stock_product, BUYER, REFERRER, rows
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, RecordingBot, TelegramLog, make_state, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

SCENARIOS=[('buy',b,f) for b in ['stock','direct','auto'] for f in ['partial','full']]+[(c,'direct',f) for c in ['random','manual'] for f in ['partial','full']]

@pytest.mark.parametrize('caller,branch,funding',SCENARIOS)
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_purchase_naming_admission(shop,monkeypatch,caller,branch,funding,representation,kind):
    async def scenario():
        c=shop
        pid=stock_product(c,links=5) if branch=='stock' else c.db.add_product(c.category_id,branch,100000,is_auto_provision=True,auto_provision_volume_gb=50,provision_server_id=7 if branch=='direct' else None)
        other=c.db.add_product(c.category_id,'Unrelated',100000)
        c.db.add_configs(other,['vless://other-1','vless://other-2'])
        code=c.db.create_discount_code('SAVE',fixed_amount=10000)
        wallet=30000 if funding=='partial' else 250000
        c.db.add_wallet_credit(BUYER,wallet);c.db.set_referred_by(BUYER,REFERRER)
        c.db.set_setting('referral_percent','10');c.db.set_setting('deliver_individual_configs_enabled','0')
        c.db.set_setting('custom_config_prefix','shop')
        state=make_state(BUYER)
        await state.update_data(discount_code_id=code,discount_amount=10000,discount_product_id=pid)
        if caller!='buy':await state.update_data(buy_name_product_id=pid,buy_name_quantity=2)
        await state.set_state('BuyFlow:waiting_config_name' if caller!='buy' else None)
        before_state=await state.get_data();before=dump(c.db)
        original=c.db.get_product
        def get(p):
            row=original(p)
            if row is None:return None
            d=dict(row)
            if p==pid and kind is not None:d['service_kind']=kind
            if p==other:d['service_kind']='composite'
            return as_row(d,representation)
        monkeypatch.setattr(c.db,'get_product',get)
        trace=[];remote=[]
        names=['count_available_configs','get_custom_config_prefix','is_custom_username_taken','add_wallet_credit','increment_discount_usage','create_order','take_unused_configs','approve_order','approve_order_auto','reward_referrer_if_first_purchase']
        for name in names:
            orig=getattr(c.db,name)
            def wrap(*a,_n=name,_f=orig,**kw):trace.append((_n,a,kw));return _f(*a,**kw)
            monkeypatch.setattr(c.db,name,wrap)
        async def provision(db,product,quantity,user_id=None,order_id=None,_branch='direct'):
            remote.append((_branch,db is c.db,product['id'],quantity,user_id,order_id))
            return [{'subscription_url':f'https://sub.example.invalid/{_branch}-{i}'} for i in [1,2]]
        async def auto(*a,**kw):return await provision(*a,**kw,_branch='auto')
        monkeypatch.setattr(handlers_user,'provision_direct',provision);monkeypatch.setattr(handlers_user,'provision_auto_config',auto)
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER,'ali','Ali'),text='valid_name')
        call=FakeCallbackQuery(log,msg.from_user,f'buy_start:{pid}:2' if caller=='buy' else 'custom_config_random_username',msg)
        bot=RecordingBot(log)
        async def invoke():
            if caller=='manual':return await find_handler(c.router,'message','buy_receive_config_name')(msg,state,bot)
            return await find_handler(c.router,'callback_query','cb_buy_start' if caller=='buy' else 'cb_buy_random_config_name')(call,state,bot)
        if kind=='composite':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await invoke()
            assert trace==[] and remote==[] and log.events==[], 'legacy naming/checkout effect before composite admission'
            assert dump(c.db)==before and await state.get_data()==before_state
            assert await state.get_state()==('BuyFlow:waiting_config_name' if caller!='buy' else None)
            return
        await invoke()
        if caller=='buy' and branch=='direct':
            assert rows(c,'SELECT COUNT(*) FROM orders')==[(0,)] and dump(c.db)==before
            assert await state.get_state()=='BuyFlow:waiting_config_name'
            assert (await state.get_data())==dict(before_state,buy_name_product_id=pid,buy_name_quantity=2)
            assert [n for n,a,k in trace]==['count_available_configs','get_custom_config_prefix']
            assert remote==[] and any(e.text and 'shop-' in e.text for e in log.events)
            return
        order=c.db.get_order(1);used=30000 if funding=='partial' else 190000
        assert (order['user_id'],order['product_id'],order['quantity'],order['base_price'],order['wallet_used'],order['discount_amount'],order['final_price'],order['discount_code_id'])==(BUYER,pid,2,200000,used,10000,190000-used,code)
        assert order['config_name']==('shop-valid_name' if caller=='manual' else None)
        assert c.db.get_wallet_credit(BUYER)==wallet-used
        assert rows(c,'SELECT used_count FROM discount_codes WHERE id=?',(code,))==[(1,)]
        effects=[n for n,a,k in trace if n in ['add_wallet_credit','increment_discount_usage','create_order','take_unused_configs','approve_order','approve_order_auto','reward_referrer_if_first_purchase']]
        assert effects[:3]==['add_wallet_credit','increment_discount_usage','create_order']
        debit=next(a for n,a,k in trace if n=='add_wallet_credit');assert debit==(BUYER,-used)
        if funding=='partial':
            assert order['status']=='pending' and effects==['add_wallet_credit','increment_discount_usage','create_order']
            assert remote==[] and c.db.get_wallet_credit(REFERRER)==0
            assert await state.get_state()=='BuyFlow:waiting_receipt'
            assert any(e.text and '160,000' in e.text for e in log.events)
        else:
            assert order['status']=='approved' and await state.get_data()=={} and await state.get_state() is None
            assert c.db.get_wallet_credit(REFERRER)==20000
            assert effects[3:]==(['take_unused_configs','approve_order','reward_referrer_if_first_purchase','add_wallet_credit'] if branch=='stock' else ['approve_order_auto','reward_referrer_if_first_purchase','add_wallet_credit'])
            assert remote==([] if branch=='stock' else [(branch,True,pid,2,BUYER,1)])
            assert sum(e.kind=='send_photo' and e.chat_id==BUYER for e in log.events)==2
        assert c.db.get_user(BUYER)['referral_first_purchase_rewarded']==int(funding=='full')
        assert rows(c,'SELECT is_used,assigned_user_id,order_id FROM configs WHERE product_id=?',(other,))==[(0,None,None)]*2
        if funding=='partial':
            assert (await state.get_data())['discount_code_id'] is None and (await state.get_data())['discount_amount']==0
    asyncio.run(scenario())
