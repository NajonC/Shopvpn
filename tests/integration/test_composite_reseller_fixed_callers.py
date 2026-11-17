"""T050jv/jw: actual fixed-supply callers; synthetic provision boundary only."""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.characterization.test_buy_start import shop, BUYER
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, make_state, find_handler
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump


def setup(shop, monkeypatch, kind, representation):
    db=shop.db
    pid=db.add_product(shop.category_id,'Selected fixed',100000)
    other=db.add_product(shop.category_id,'Unrelated composite',90000)
    allowed=db.add_product(shop.category_id,'Allowed sibling',80000)
    server_id=db.add_panel_server('Synthetic','marzban','https://panel.example.invalid','synthetic','synthetic')
    server=db.get_panel_server(server_id)
    with db._get_conn() as conn:conn.execute('UPDATE users SET is_reseller=1 WHERE telegram_id=?',(BUYER,))
    db.set_reseller_supply_model(BUYER,'fixed_product',pid)
    for p in (pid,other,allowed):db.grant_reseller_product_credit(BUYER,p,3)
    # Keep the wrong-owner mutant's unrelated credit precondition valid.
    db.grant_reseller_product_credit(1002,pid,3)
    get=db.get_product;inventory=db.get_reseller_product_inventory
    def project(row,key):
        d=dict(row)
        if d[key]==pid and kind is not None:d['service_kind']=kind
        if d[key]==other:d['service_kind']='composite'
        return as_row(d,representation)
    monkeypatch.setattr(db,'get_product',lambda p:project(get(p),'id'))
    monkeypatch.setattr(db,'get_reseller_product_inventory',lambda u:[project(r,'product_id') for r in inventory(u)])
    monkeypatch.setattr(db,'get_reseller_panel',lambda u:server)
    monkeypatch.setattr(db,'get_custom_config_prefix',lambda:'prefix')
    return db,pid,other,allowed,server_id

@pytest.mark.parametrize('entry',['panel','pick'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_fixed_selection(shop,monkeypatch,entry,representation,kind):
    db,pid,other,allowed,sid=setup(shop,monkeypatch,kind,representation)
    before=dump(db)
    async def scenario():
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER));state=make_state(BUYER)
        await state.set_state('preserved');await state.update_data(keep=7)
        if entry=='panel':
            await find_handler(shop.router,'message','reseller_panel_open')(msg,state)
            buttons=[b.callback_data for e in log.events if e.reply_markup and hasattr(e.reply_markup,'inline_keyboard') for row in e.reply_markup.inline_keyboard for b in row]
            assert (f'reseller_fixed:{pid}' in buttons)==(kind!='composite'),'selected composite fixed button exposed'
            assert f'reseller_fixed:{other}' not in buttons,'unrelated composite fixed button exposed'
            assert f'reseller_fixed:{allowed}' in buttons,'valid legacy fixed button hidden'
            assert await state.get_state() is None
        else:
            call=FakeCallbackQuery(log,msg.from_user,f'reseller_fixed:{pid}',msg)
            fn=find_handler(shop.router,'callback_query','cb_reseller_fixed_product')
            if kind=='composite':
                with pytest.raises(ValueError,match='^composite_unsupported$'):await fn(call,state)
                assert not log.events and await state.get_data()=={'keep':7} and await state.get_state()=='preserved'
            else:
                await fn(call,state)
                assert await state.get_data()=={'fixed_product_id':pid,'panel_server_id':sid}
                assert str(await state.get_state()).endswith(':waiting_fixed_product_username')
                assert any('Selected fixed' in (e.text or '') for e in log.events)
        assert dump(db)==before
    asyncio.run(scenario())

@pytest.mark.parametrize('entry',['random','manual'])
@pytest.mark.parametrize('outcome',['success','provision_error','record_error'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_fixed_fulfillment(shop,monkeypatch,entry,outcome,representation,kind):
    db,pid,other,allowed,sid=setup(shop,monkeypatch,kind,representation)
    effects=[]
    async def provision(backend,user,product,quantity,**kw):
        effects.append(('provision',backend is db,user,product,quantity,kw))
        if outcome=='provision_error':raise handlers_user.ProvisionError('synthetic provision failure')
        assert db.consume_reseller_product_credit(user,product,quantity)
        return [{'username':kw['username'],'product_name':'Selected fixed','volume_gb':7,'duration_days':11,'subscription_url':'https://fixed.example.invalid/selected'}]
    monkeypatch.setattr(handlers_user,'provision_reseller_fixed_product',provision)
    async def delete(username):effects.append(('delete',username))
    monkeypatch.setattr(handlers_user,'get_provider',lambda server:SimpleNamespace(delete_user=delete))
    mirror=db.get_or_create_mirror_panel_server;record=db.add_custom_config;grant=db.grant_reseller_product_credit
    def mirrored(server):effects.append(('mirror',server['id']));return mirror(server)
    def recorded(*args,**kw):
        effects.append(('record',args,kw))
        if outcome=='record_error':raise RuntimeError('synthetic record failure')
        return record(*args,**kw)
    def refunded(*args,**kw):effects.append(('refund',args,kw));return grant(*args,**kw)
    monkeypatch.setattr(db,'get_or_create_mirror_panel_server',mirrored)
    monkeypatch.setattr(db,'add_custom_config',recorded)
    monkeypatch.setattr(db,'grant_reseller_product_credit',refunded)
    before=dump(db)
    async def scenario():
        log=TelegramLog();msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER),text='manual_name');state=make_state(BUYER)
        initial={'fixed_product_id':pid,'panel_server_id':sid,'keep':7}
        await state.set_state('ResellerFlow:waiting_fixed_product_username');await state.update_data(**initial)
        call=FakeCallbackQuery(log,msg.from_user,'custom_config_random_username',msg)
        fn=find_handler(shop.router,'callback_query' if entry=='random' else 'message','cb_reseller_fixed_random_username' if entry=='random' else 'reseller_fixed_product_username')
        if kind=='composite':
            with pytest.raises(ValueError,match='^composite_unsupported$'):await fn(call if entry=='random' else msg,state)
            assert not effects,'composite reached provision/credit/record/compensation'
            assert dump(db)==before and not log.events
            assert await state.get_data()==initial and await state.get_state()=='ResellerFlow:waiting_fixed_product_username'
            return
        await fn(call if entry=='random' else msg,state)
        username=effects[0][-1]['username']
        assert username=='prefix-manual_name' if entry=='manual' else username.startswith('prefix-r') and len(username)==16
        assert effects[0]==('provision',True,BUYER,pid,1,{'username_prefix':'prefix','username':username})
        assert db.get_reseller_product_credit(BUYER,pid)==(2 if outcome=='success' else 3)
        assert db.get_reseller_product_credit(BUYER,other)==3 and db.get_reseller_product_credit(BUYER,allowed)==3
        assert await state.get_state() is None and await state.get_data()=={}
        text='\n'.join(e.text or '' for e in log.events)
        rows=db.get_custom_configs_for_user(BUYER)
        if outcome=='provision_error':
            assert len(effects)==1 and not rows and dump(db)==before
            assert 'synthetic provision failure' in text
        else:
            assert effects[1]==('mirror',sid)
            assert effects[2][0]=='record' and effects[2][1][0]==BUYER
            assert effects[2][1][2:]==(username,7,11,'https://fixed.example.invalid/selected') and effects[2][2]=={'source':'reseller'}
            if outcome=='record_error':
                assert [e[0] for e in effects]==['provision','mirror','record','delete','refund']
                assert effects[3]==('delete',username) and effects[4][1]==(BUYER,pid,1)
                assert not rows and 'ناموفق' in text and 'https://fixed.example.invalid' not in text
            else:
                assert len(effects)==3 and len(rows)==1
                row=rows[0]
                assert (row['user_id'],row['username'],row['volume_gb'],row['duration_days'],row['subscription_url'],row['source'])==(BUYER,username,7,11,'https://fixed.example.invalid/selected','reseller')
                assert row['panel_server_id']==effects[2][1][1]
                assert 'https://fixed.example.invalid/selected' in text and '7 گیگ' in text and '11 روز' in text and 'Selected fixed' in text
    asyncio.run(scenario())
