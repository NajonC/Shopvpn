"""T050jt/ju original Astra #11/#12: invite gifts and off-catalog issuance.
Real start/reward SQL and registered admin callers, synthetic provision/Telegram.
"""
import asyncio
import inspect
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
import handlers_admin
from tests.characterization.test_buy_start import shop, stock_product, BUYER, REFERRER, OWNER
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, RecordingBot, TelegramLog, make_state, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump


def projected_products(db,monkeypatch,pid,other,kind,representation):
    original=db.get_product;all_products=db.get_all_products
    def project(row):
        if row is None:return None
        d=dict(row)
        if d['id']==pid and kind is not None:d['service_kind']=kind
        if d['id']==other:d['service_kind']='composite'
        return as_row(d,representation)
    monkeypatch.setattr(db,'get_product',lambda key:project(original(key)))
    monkeypatch.setattr(db,'get_all_products',lambda *a,**kw:[project(r) for r in all_products(*a,**kw)])

@pytest.mark.parametrize('entry',['start','helper'])
@pytest.mark.parametrize('auto',[True,False])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_referral_gift(shop,monkeypatch,entry,auto,representation,kind):
    db=shop.db;pid=stock_product(shop,links=2);other=db.add_product(shop.category_id,'Unrelated',50000)
    if auto:
        with db._get_conn() as conn:conn.execute('UPDATE products SET is_auto_provision=1,provision_server_id=42 WHERE id=?',(pid,))
    projected_products(db,monkeypatch,pid,other,kind,representation)
    for key,val in {'referral_invite_bonus_enabled':'1','referral_invite_bonus_amount':'5000','referral_invite_bonus_max_count':'0','referral_free_config_enabled':'1','referral_free_config_threshold':'1','referral_free_config_product_id':str(pid)}.items():db.set_setting(key,val)
    effects=[]
    async def provision(database,product,quantity,user_id):
        effects.append((database is db,dict(product),quantity,user_id))
        return [{'subscription_url':'https://gift.example.invalid/selected'}]
    monkeypatch.setattr(handlers_user,'provision_direct',provision)
    before=dump(db)
    async def scenario():
        log=TelegramLog();bot=RecordingBot(log);msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER,'new','N'),text=f'/start ref{REFERRER}')
        start=find_handler(shop.router,'message','cmd_start')
        if entry=='start':await start(msg,make_state(BUYER),bot)
        else:
            helper=inspect.getclosurevars(start).nonlocals['_handle_referral_invite_rewards']
            await helper(bot,REFERRER,{'invite_bonus':5000,'free_config_product_id':pid})
        rewards=[e for e in log.events if e.kind=='send_message' and e.chat_id==REFERRER]
        assert any('5,000' in (e.text or '') for e in rewards),'invite-only bonus notification suppressed'
        if kind=='composite':
            assert not effects,'composite gift provisioned'
            assert any('composite_unsupported' in (e.text or '') for e in rewards),'missing explicit gift refusal'
            assert not any('https://gift.example.invalid' in (e.text or '') or 'برنده' in (e.text or '') for e in rewards)
        else:
            if auto:
                assert effects==[(True,dict(db.get_product(pid)),1,REFERRER)]
                assert any('https://gift.example.invalid/selected' in (e.text or '') and 'Stock 30d' in e.text for e in rewards)
            else:assert not effects and any('پشتیبانی' in (e.text or '') for e in rewards)
        if entry=='start':
            user=db.get_user(BUYER);ref=db.get_user(REFERRER)
            assert user['referred_by']==REFERRER and user['referral_invite_bonus_given']==1
            assert db.get_wallet_credit(REFERRER)==5000
            assert ref['referral_free_config_given']==(0 if kind=='composite' else 1),'inappropriate gift bookkeeping'
            assert user['referral_first_purchase_rewarded']==0 and ref['referral_first_purchase_rewarded']==0
            assert any(e.kind=='message_answer' and e.chat_id==BUYER for e in log.events)
        else:assert dump(db)==before
    asyncio.run(scenario())

@pytest.mark.parametrize('entry',['selection','stock','direct'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_admin_random_issuance(shop,monkeypatch,entry,representation,kind):
    db=shop.db;pid=stock_product(shop,links=1);other=db.add_product(shop.category_id,'Unrelated',50000)
    allowed=db.add_product(shop.category_id,'Allowed legacy',60000)
    if entry=='direct':
        with db._get_conn() as conn:conn.execute('UPDATE products SET provision_server_id=42 WHERE id=?',(pid,))
    projected_products(db,monkeypatch,pid,other,kind,representation)
    effects=[]
    async def provision(database,product,quantity,user_id):
        effects.append((database is db,dict(product),quantity,user_id))
        return [{'subscription_url':'https://admin.example.invalid/selected','volume_gb':7,'duration_days':11}]
    monkeypatch.setattr(handlers_admin,'provision_direct',provision)
    before=dump(db)
    async def scenario():
        log=TelegramLog();msg=FakeMessage(log,OWNER,from_user=FakeUser(OWNER))
        call=FakeCallbackQuery(log,msg.from_user,'adm_random_cfg' if entry=='selection' else f'adm_randomcfg_prod:{pid}',msg)
        router=handlers_admin.create_admin_router(db,is_main_bot=True)
        fn=find_handler(router,'callback_query','cb_admin_random_cfg' if entry=='selection' else 'cb_admin_random_cfg_pick')
        if kind=='composite' and entry!='selection':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await fn(call)
            assert dump(db)==before and not effects and not log.events
        else:
            await fn(call)
            text='\n'.join(e.text or '' for e in log.events)
            if entry=='selection':
                buttons=[b.callback_data for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row]
                assert (f'adm_randomcfg_prod:{pid}' in buttons)==(kind!='composite'),'composite off-catalog selection exposed'
                assert f'adm_randomcfg_prod:{other}' not in buttons,'unrelated composite issuance exposed'
                assert f'adm_randomcfg_prod:{allowed}' in buttons,'valid legacy issuance hidden'
                assert dump(db)==before and not effects
            elif entry=='direct':
                assert effects==[(True,dict(db.get_product(pid)),1,OWNER)]
                assert 'https://admin.example.invalid/selected' in text and '7 گیگ' in text and '11 روز' in text and 'Stock 30d' in text
                assert dump(db)==before
            else:
                with db._get_conn() as conn:row=conn.execute('SELECT is_used,assigned_user_id,assigned_at,expires_at FROM configs WHERE product_id=?',(pid,)).fetchone()
                assert tuple(row)[:2]==(1,OWNER) and row['assigned_at'] and row['expires_at']
                assert 'vless://stock-1' in text and 'Stock 30d' in text and not effects
    asyncio.run(scenario())
