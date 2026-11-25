"""R23/R24: independent LM admission at six resumed dedicated callers.

Authentic compact producer bytes; permissive downstream finalizer records its exact
arguments and requester state, so a later safeguard cannot hide entry admission.
"""
import asyncio
from types import SimpleNamespace
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,callback_rows
from tests.integration.test_composite_dedicated_fulfillment import dedicated,fulfillment,OWNER,TOKEN,USERNAME
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker
from tests._harness.legacy_bot import find_handler
from tests.integration.test_composite_ai_catalog_legacy import dump
import handlers_user

ENTRIES=['continue','token','owner_self','owner_external','selfok','externalok','externalno']

@pytest.fixture
def preparation(dedicated,monkeypatch):
    c=dedicated;c.trace=[];c.reads=[];c.log=TelegramLog();c.storage=MemoryStorage();c.bot.id=1
    real=c.db.get_reseller_request
    def read(rid):c.reads.append(rid);return real(rid)
    monkeypatch.setattr(c.db,'get_reseller_request',read)
    for name in ('set_reseller_request_bot','set_reseller_request_status'):
        original=getattr(c.db,name)
        def observe(*a,_name=name,_real=original,**kw):
            c.trace.append((_name,a,kw));return _real(*a,**kw)
        monkeypatch.setattr(c.db,name,observe)
    for name in ('set_state','update_data','clear'):
        original=getattr(FSMContext,name)
        async def observe(context,*a,_name=name,_real=original,**kw):
            c.trace.append(('fsm_'+_name,context.key.chat_id,a,kw));return await _real(context,*a,**kw)
        monkeypatch.setattr(FSMContext,name,observe)
    claim=c.db.claim_reseller_request_finalization
    def observe_claim(rid):
        key=c.requester_state.key
        data=c.storage.storage[key]
        c.trace.append(('finalizer_claim',data.state,dict(data.data)))
        return claim(rid)
    monkeypatch.setattr(c.db,'claim_reseller_request_finalization',observe_claim)
    notice=c.bot.send_message
    async def send(uid,text,**kw):
        data=c.storage.storage[c.requester_state.key]
        c.dispatch_states.append((uid,data.state,dict(data.data)))
        c.trace.append(('send',uid,text,kw,dict(real(c.rid))))
        await notice(uid,text,**kw)
    c.bot.send_message=send
    class RemoteBot:
        def __init__(self,token):
            assert token==TOKEN
            self.session=SimpleNamespace(close=self.close)
        async def get_me(self):
            c.trace.append(('get_me',tuple(c.reads)));return SimpleNamespace(username=USERNAME)
        async def close(self):c.trace.append(('remote_close',))
    monkeypatch.setattr(handlers_user,'Bot',RemoteBot)
    async def finalizer(req,bot,dispatcher):
        data=c.storage.storage[c.requester_state.key]
        c.trace.append(('finalizer',dict(req),bot,dispatcher.storage,data.state,dict(data.data)))
    handler=find_handler(c.router,'callback_query','reseller_request_owner_id_confirmed')
    cell=handler.__closure__[handler.__code__.co_freevars.index('_finalize_dedicated_bot_reseller')]
    monkeypatch.setattr(c,'finalizer_cell',cell,raising=False)
    original=cell.cell_contents
    cell.cell_contents=finalizer
    yield c
    cell.cell_contents=original


def enter(c,entry,req,monkeypatch):
    """Return actual registered dispatch coroutine; not collected as a test."""
    async def scenario():
        actor=OWNER
        if entry in ('externalok','externalno'):actor=OWNER
        requester=req['user_id']
        state=FSMContext(storage=c.storage,key=StorageKey(bot_id=1,chat_id=requester,user_id=requester))
        states={'continue':'preserved','token':'ResellerRequestFlow:waiting_bot_token',
                'owner_self':'ResellerRequestFlow:waiting_owner_id','owner_external':'ResellerRequestFlow:waiting_owner_id',
                'selfok':'ResellerRequestFlow:waiting_owner_id_confirm','externalok':'preserved','externalno':'preserved'}
        initial={'resreq_request_id':req['id'],'keep':7}
        await state.set_state(states[entry]);await state.update_data(**initial)
        c.trace.clear();c.reads.clear();c.effects.clear();c.messages.clear();c.dispatch_states=[]
        def record(kind,*values):c.trace.append((kind,*values,dict(c.db.get_reseller_request(req['id']))))
        class Message(FakeMessage):
            async def answer(self,text,**kw):record('prompt',self.chat.id,text,kw);return await super().answer(text,**kw)
            async def edit_reply_markup(self,**kw):record('markup',self.chat.id,kw)
            async def edit_text(self,text,**kw):record('edit',self.chat.id,text,kw);return await super().edit_text(text,**kw)
        msg=Message(c.log,actor,from_user=FakeUser(actor),text=TOKEN if entry=='token' else str(6102 if entry=='owner_external' else OWNER))
        msg.bot=c.bot
        callback={'continue':f"resreq_continue:{req['id']}",'selfok':'resreq_ownerok','externalok':f"resreq_ownerx_ok:{req['id']}",'externalno':f"resreq_ownerx_no:{req['id']}"}
        c.requester_state=state;c.initial=initial;c.initial_state=states[entry]
        if entry in callback:
            call=FakeCallbackQuery(c.log,FakeUser(actor),callback[entry],msg)
            return await c.router.propagate_event('callback_query',call,state=state,raw_state=await state.get_state(),bot=c.bot,dispatcher=SimpleNamespace(storage=c.storage))
        return await c.router.propagate_event('message',msg,state=state,raw_state=await state.get_state(),bot=c.bot,dispatcher=SimpleNamespace(storage=c.storage))
    return scenario()


def refusal(c,before):
    assert all(e[0]=='prompt' for e in c.trace) and c.effects==[], 'composite stored preparation reached FSM/remote/write/markup/finalizer'
    assert dump(c.db)==before and not c.path.parent.exists(), 'composite preparation changed SQL/files'
    assert c.log.events and all(e.text=='composite_unsupported' for e in c.log.events), 'explicit stored preparation composite reason'
    assert all(e.reply_markup is None for e in c.log.events)


@pytest.mark.parametrize('entry',ENTRIES)
@pytest.mark.parametrize('marker',['request','later','legacy',None,'unrelated','nonfixed'])
def test_dedicated_selectors(preparation,initial_supply,monkeypatch,entry,marker):
    c=preparation
    # initial_supply shares fulfillment, and supplies the real producer's pricing seams.
    req=produced(initial_supply)
    c.stored_rid=req['id']
    c.db.set_reseller_request_status(req['id'],'awaiting_bot_info',owner_telegram_id=OWNER,
        user_id=6102 if entry.startswith('external') else OWNER,bot_choice='dedicated')
    c.db.set_reseller_request_bot(req['id'],TOKEN,USERNAME)
    sibling=c.db.create_reseller_request(6102,0,'Untouched',tier_code='vip')
    select_marker(c,marker)
    if marker=='nonfixed':
        c.db.set_reseller_request_status(req['id'],'awaiting_bot_info',supply_model='volume_credit',supply_product_id=None,supply_qty=None,request_text='Freeform request')
        with c.db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?",(req['id'],))
            conn.execute("UPDATE products SET service_kind='composite'")
    req=dict(c.db.get_reseller_request(req['id']))
    old_sibling=dict(c.db.get_reseller_request(sibling))
    # Token stage is independent of prior token submission; stored token initially empty.
    if entry=='token':c.db.set_reseller_request_bot(req['id'],None,None)
    if entry in ('owner_self','owner_external'):c.db.set_reseller_request_status(req['id'],'awaiting_bot_info',owner_telegram_id=None)
    c.rid=req['id'];req=dict(c.db.get_reseller_request(c.rid))
    before=dump(c.db)
    async def run():
        await enter(c,entry,req,monkeypatch)
        state=c.requester_state;row=dict(c.db.get_reseller_request(c.rid))
        assert dict(c.db.get_reseller_request(sibling))==old_sibling, 'dedicated selected versus sibling invariant'
        if marker in ('request','later'):
            refusal(c,before)
            assert await state.get_data()==c.initial and await state.get_state()==c.initial_state, 'composite requester FSM retained'
            return
        names=[x[0] for x in c.trace]
        if entry=='continue':
            assert names==['fsm_set_state','fsm_update_data','prompt'], 'continue exact FSM-before-prompt order'
            assert await state.get_state()=='ResellerRequestFlow:waiting_bot_token' and await state.get_data()==c.initial
            assert c.trace[-1][1:4]==(OWNER,'🤖 توکن بات نمایندگی خودتان را از @BotFather ارسال کنید:',{})
            assert dump(c.db)==before and c.effects==[]
        elif entry=='token':
            assert names==['get_me','remote_close','set_reseller_request_bot','set_reseller_request_status','fsm_update_data','fsm_set_state','prompt'], 'token identity/write/FSM/prompt order'
            # Admission must read the selected persisted request BEFORE remote identity.
            # Production currently lacks this read: its legacy path stays allowed;
            # the composite case independently proves the missing T053 guard.
            assert c.trace[2][1:]==((c.rid,TOKEN,USERNAME),{}), 'exact stored token username request'
            assert row['bot_token']==TOKEN and row['bot_username']==USERNAME
            assert await state.get_data()==dict(c.initial,resreq_bot_token=TOKEN,resreq_bot_username=USERNAME)
            assert await state.get_state()=='ResellerRequestFlow:waiting_owner_id'
            assert c.trace[-1][1:4]==(OWNER,f'✅ توکن معتبر است: @{USERNAME}\n\nحالا آیدی عددی تلگرام خودتان (که مالک این بات خواهد بود) را ارسال کنید:',{})
            assert c.trace[-1][-1]['bot_token']==TOKEN and c.trace[-1][-1]['bot_username']==USERNAME
            assert c.effects==[]
        elif entry in ('owner_self','owner_external'):
            chosen=6102 if entry=='owner_external' else OWNER
            assert c.trace[0]==('set_reseller_request_status',(c.rid,'awaiting_bot_info'),{'owner_telegram_id':chosen}), 'exact nominated owner persistence'
            assert row['owner_telegram_id']==chosen
            assert {k:v for k,v in row.items() if k not in ('owner_telegram_id','updated_at')}=={k:v for k,v in req.items() if k not in ('owner_telegram_id','updated_at')}
            if entry=='owner_self':
                assert names==['set_reseller_request_status','fsm_update_data','fsm_set_state','prompt']
                assert await state.get_state()=='ResellerRequestFlow:waiting_owner_id_confirm'
                assert await state.get_data()==dict(c.initial,resreq_owner_id=OWNER)
                prompt=c.trace[-1];assert prompt[1]==OWNER and prompt[2]==f'آیدی عددی وارد‌شده: `{OWNER}`\n\nاین عدد از این به بعد مالکِ بات نمایندگی و صاحبِ اعتبار/موجودی آن خواهد بود. آیا تایید می‌کنید؟' and prompt[-1]['owner_telegram_id']==OWNER
                assert callback_rows(prompt[3]['reply_markup'])==[['resreq_ownerok'],['resreq_ownerretry']]
            else:
                assert names==['set_reseller_request_status','fsm_clear','fsm_set_state','send','prompt'], 'external owner clear before notification'
                # FSMContext.clear calls set_state(None) on this actual framework.
                assert await state.get_state() is None and await state.get_data()=={}
                send=c.trace[-2];assert send[1]==6102 and send[2]==f'🏪 کاربری با آیدی عددی {OWNER} درخواست کرده که شما مالکِ یک بات نمایندگی (@{USERNAME}) با 0 گیگ اعتبار حجمی اولیه باشید.\n\nبا تایید، این بات و کلِ اعتبار/موجودیِ آن از این پس متعلق به آیدی شما (همین چت) خواهد بود. آیا تایید می‌کنید؟'
                assert c.dispatch_states==[(6102,None,{})], 'requester clear before nominated owner dispatch'
                assert send[-1]['owner_telegram_id']==6102 and callback_rows(send[3]['reply_markup'])==[[f'resreq_ownerx_ok:{c.rid}'],[f'resreq_ownerx_no:{c.rid}']]
                assert c.trace[-1][1:3]==(OWNER,'✅ درخواست تاییدِ مالکیت برای آیدی 6102 ارسال شد. تا وقتی خودشان تایید نکنند، نمایندگی نهایی نمی‌شود.')
                assert callback_rows(c.trace[-1][3]['reply_markup'])==[[f'resreq_cancel:{c.rid}']]
            assert c.effects==[]
        elif entry in ('selfok','externalok'):
            expected=['fsm_clear','fsm_set_state','finalizer'] if entry=='selfok' else ['markup','finalizer']
            assert names==expected, 'dedicated decision clear or markup before finalizer'
            handoff=c.trace[-1]
            expected_state=None if entry=='selfok' else c.initial_state
            expected_data={} if entry=='selfok' else c.initial
            assert handoff==('finalizer',req,c.bot,c.storage,expected_state,expected_data), 'exact dedicated finalizer arguments state ordering'
            assert await state.get_state()==expected_state and await state.get_data()==expected_data
            if entry=='externalok':assert c.trace[0][1:3]==(OWNER,{'reply_markup':None}), 'exact nominated actor markup'
            assert dump(c.db)==before and c.effects==[], 'permissive dedicated handoff preserves SQL'
        else:
            assert names==['set_reseller_request_status','edit','fsm_set_state','send'], 'external reject write/edit/FSM/notice order'
            assert c.trace[0]==('set_reseller_request_status',(c.rid,'awaiting_bot_info'),{'owner_telegram_id':None})
            assert row['owner_telegram_id'] is None and row['status']=='awaiting_bot_info'
            assert {k:v for k,v in row.items() if k not in ('owner_telegram_id','updated_at')}=={k:v for k,v in req.items() if k not in ('owner_telegram_id','updated_at')}
            assert await state.get_state()=='ResellerRequestFlow:waiting_owner_id' and await state.get_data()==c.initial
            edit=c.trace[1];assert edit[1:4]==(OWNER,'❌ درخواست مالکیت این نمایندگی را رد کردید.',{'reply_markup':None}) and edit[-1]['owner_telegram_id'] is None
            send=c.trace[-1];assert send[1]==6102 and send[2]==f'❌ آیدی {OWNER} مالکیت نمایندگی #{c.rid} شما را نپذیرفت.\n\nلطفاً یک آیدی عددی دیگر (یا آیدی عددی خودتان) را ارسال کنید:'
            assert send[-1]['owner_telegram_id'] is None and c.effects==[] and not c.path.parent.exists()
            assert c.dispatch_states==[(6102,'ResellerRequestFlow:waiting_owner_id',c.initial)], 'requester FSM restored before rejection notice'
    asyncio.run(run())
