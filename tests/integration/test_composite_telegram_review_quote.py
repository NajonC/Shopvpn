"""B03 P05: independently resumed actual registered review/quotation entries."""
import asyncio
import copy
import json
from types import SimpleNamespace
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.base import StorageKey
from tests._harness.legacy_bot import FakeUser,FakeMessage,FakeCallbackQuery,TelegramLog,TelegramEvent
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,project,stored,OWNER
import handlers_admin

@pytest.fixture
def review(initial_supply,monkeypatch):
    c=initial_supply;c.storage=MemoryStorage();c.bot.id=77;c.log=TelegramLog();c.observed=[]
    c.router=handlers_admin.create_admin_router(c.db,is_main_bot=True)
    c.key=StorageKey(bot_id=77,chat_id=9001,user_id=9001)
    c.context=FSMContext(storage=c.storage,key=c.key)
    def state():
        v=c.storage.storage[c.key];return copy.deepcopy((v.state,v.data))
    c.reviewstate=state
    for name in ['claim_reseller_request','quote_reseller_request']:
        real=getattr(c.db,name)
        def observe(*args,_name=name,_real=real,**kw):
            c.events.append((_name,args,kw,c.snapshot(),state()));return _real(*args,**kw)
        monkeypatch.setattr(c.db,name,observe)
    async def notice(uid,text,**kw):c.messages.append((uid,text,kw,c.snapshot(),state()))
    c.bot.send_message=notice
    class Log(TelegramLog):
        def record(self,event):
            c.observed.append((event,c.snapshot(),state()));super().record(event)
    c.log=Log()
    return c

class ReviewMessage(FakeMessage):
    async def edit_reply_markup(self,reply_markup=None,**kw):
        self.log.record(TelegramEvent("edit_reply_markup",self.chat.id,self.message_id,None,reply_markup=reply_markup))
        return self

def enter(c,entry,rid):
    async def scenario():
        message=ReviewMessage(c.log,9001,from_user=FakeUser(9001),text='12000' if entry=='price' else 'Synthetic review')
        if entry=='price':
            return await c.router.propagate_event('message',message,bot=c.bot,state=c.context,raw_state='preserved' if entry in ('panel','approve') else 'AdminResellerRequestFlow:waiting_price')
        data={'approve':f'resreq_approve:{rid}','panel':f'resreq_panel:{rid}:{c.panel}','toggle':'rrpm:t:0','confirm':'rrpm:ok'}[entry]
        return await c.router.propagate_event('callback_query',FakeCallbackQuery(c.log,FakeUser(9001),data,message),bot=c.bot,state=c.context,raw_state='AdminResellerRequestFlow:waiting_payment_methods')
    return asyncio.run(scenario())

@pytest.mark.parametrize('entry',['approve','panel','price','toggle','confirm'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_review_quote_boundary(review,monkeypatch,entry,marker):
    c=review;c.db.update_reseller_tier('gold',is_enabled=1)
    c.db.set_setting('card_to_card_enabled','1')
    methods=[m for m in c.db.get_payment_methods_catalog(True) if m['key']!='wallet'];assert methods
    method=methods[0]['key']
    # Two valid choices make toggle removal observable and leave confirmation valid.
    c.db.set_reseller_payment_methods('gold',[method])
    req=stored(c,'single')
    with c.db._get_conn() as conn:
        conn.execute('UPDATE reseller_requests SET tier_code=?,status=?,claimed_by=?,reviewed_by=NULL WHERE id=?',('gold','pending_review',None if entry=='approve' else 9001,req['id']))
    sibling=c.db.create_reseller_request(6102,0,'sibling',0,'fixed_product',c.sibling,2)
    data={'keep':7,'resreq_request_id':req['id'],'resreq_panel_id':c.panel}
    if entry in ('panel','approve'):data={'keep':7}
    state='preserved' if entry in ('panel','approve') else 'AdminResellerRequestFlow:waiting_price'
    if entry in ('toggle','confirm'):
        data.update(resreq_price=12000,resreq_pm_items=[[m['key'],m['label']] for m in methods],resreq_pm_selected=[method]);state='AdminResellerRequestFlow:waiting_payment_methods'
    async def seed():
        await c.context.set_state(state);await c.context.set_data(data)
    asyncio.run(seed());project(c,monkeypatch,marker)
    before=c.snapshot();fsm=c.reviewstate();c.events.clear();c.effects.clear();c.messages.clear()
    enter(c,entry,req['id'])
    if marker=='composite':
        assert c.events==[] and c.effects==[], 'composite review reached own claim/quote/audit'
        assert c.reviewstate()==fsm and c.snapshot()==before, 'composite review changed SQL/FSM before admission'
        assert c.messages==[] and all(e.kind=='callback_answer' or (entry=='price' and e.kind=='message_answer' and 'composite' in (e.text or '')) for e in c.log.events), 'composite review published actionable prompt'
        assert any('composite' in (e.text or '').lower() and (entry=='price' or e.show_alert) for e in c.log.events), 'explicit composite refusal reason'
        return
    assert c.snapshot()['requests'][1]==before['requests'][1], 'review sibling retained'
    events=[e for e in c.events if e[0]!="set_reseller_request_status"]
    prompts=[r for r in c.observed if r[0].kind=='message_answer']
    if entry=='approve':
        assert [e[0] for e in events]==['claim_reseller_request']
        assert events[0][1:3]==((req['id'],9001),{}), 'exact claim target actor'
        assert c.snapshot()['requests'][0]['claimed_by']==9001
        assert len(prompts)==1 and prompts[0][1]['requests'][0]['claimed_by']==9001, 'claim before panel prompt'
        callbacks=[b.callback_data for row in prompts[0][0].reply_markup.inline_keyboard for b in row]
        assert f"resreq_panel:{req['id']}:{c.panel}" in callbacks, 'exact panel pick request panel'
        assert c.reviewstate()==fsm
    elif entry=='panel':
        assert events==[] and c.snapshot()==before
        assert c.reviewstate()==('AdminResellerRequestFlow:waiting_price',{'keep':7,'resreq_request_id':req['id'],'resreq_panel_id':c.panel}), 'exact panel request and panel FSM'
        assert len(prompts)==1 and prompts[0][2]==c.reviewstate(), 'panel FSM before price prompt'
        assert 'هزینه' in prompts[0][0].text
    elif entry=='price':
        assert events==[] and c.snapshot()==before
        final=c.reviewstate();assert final[0]=='AdminResellerRequestFlow:waiting_payment_methods'
        assert final[1]['resreq_price']==12000 and final[1]['resreq_request_id']==req['id'] and final[1]['resreq_panel_id']==c.panel
        assert final[1]['resreq_pm_items']==[[m['key'],m['label']] for m in methods] and final[1]['resreq_pm_selected']==[method]
        assert len(prompts)==1 and prompts[0][2]==final and '12,000' in prompts[0][0].text, 'price FSM before methods prompt'
    elif entry=='toggle':
        assert events==[] and c.snapshot()==before
        assert c.reviewstate()==(state,{**data,'resreq_pm_selected':[]}), 'exact toggle method persistence'
        edits=[r for r in c.observed if r[0].kind=='edit_reply_markup']
        assert len(edits)==1 and edits[0][2]==c.reviewstate(), 'toggle persists before markup'
    else:
        assert [e[0] for e in events]==['quote_reseller_request','log_admin_action'], 'quote before audit'
        assert events[0][1:3]==((req['id'],12000,c.panel,9001,None,None,[method]),{}), 'exact quote request price panel actor methods'
        assert events[0][4]==(None,{}), 'FSM clear before quote persistence'
        target=c.snapshot()['requests'][0]
        assert target['status']=='awaiting_payment' and target['price_toman']==12000 and target['panel_server_id']==c.panel and target['reviewed_by']==9001 and json.loads(target['payment_methods'])==[method], 'exact persisted quotation'
        detail=f"درخواست #{req['id']} | کاربر {OWNER} | هزینه: 12,000 | روش‌ها: {method}"
        assert events[1][1:3]==((9001,'reseller_request_quote',detail),{}), 'exact quotation audit'
        assert events[1][3]['requests'][0]==target, 'quote persists before audit'
        assert c.reviewstate()==(None,{}), 'confirmation clears FSM'
        assert len(c.messages)==1 and c.messages[0][0]==OWNER, 'exact quotation recipient'
        uid,text,kw,snap,fs=c.messages[0]
        assert snap==c.snapshot() and fs==(None,{}), 'quote audit clear before customer publication'
        callbacks=[b.callback_data for row in kw['reply_markup'].inline_keyboard for b in row]
        assert f"resreq_pay:{req['id']}" in callbacks and '12,000' in text, 'exact quotation payment callback price'
    if entry!='price':assert c.log.events[-1].kind=='callback_answer' or entry=='confirm'
