"""B05 P09 C15: four independently dispatched termination boundaries, real SQL/FSM."""
import asyncio
import copy
import sqlite3
from types import SimpleNamespace
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,callback_rows
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,project,stored,OWNER
from tests.integration.test_composite_ai_catalog_legacy import dump
import handlers_admin

ENTRIES=['reject','payreject','reason_rejected','reason_payment_rejected','cancel']
REASON='Synthetic valid rejection'

@pytest.fixture
def termination(initial_supply,monkeypatch):
    c=initial_supply;c.trace=[];c.storage=MemoryStorage();c.bot.id=77;c.log=TelegramLog()
    c.router=handlers_admin.create_admin_router(c.db,is_main_bot=True)
    def fsms():return {k.chat_id:(v.state,copy.deepcopy(v.data)) for k,v in c.storage.storage.items()}
    c.fsms=fsms
    def record(name,*args):c.trace.append((name,*args,c.snapshot(),fsms()))
    c.record=record
    for name in ('update_data','set_state','clear'):
        real=getattr(FSMContext,name)
        async def observe(ctx,*a,_name=name,_real=real,**kw):
            record('fsm_'+_name,ctx.key.chat_id,a,kw);return await _real(ctx,*a,**kw)
        monkeypatch.setattr(FSMContext,name,observe)
    for name in ('reject_reseller_request','admin_cancel_reseller_request','log_admin_action'):
        real=getattr(c.db,name)
        def observe(*a,_name=name,_real=real,**kw):
            record(_name,a,kw);return _real(*a,**kw)
        monkeypatch.setattr(c.db,name,observe)
    async def notice(uid,text,**kw):record('notice',uid,text,kw)
    c.bot.send_message=notice
    return c

@pytest.mark.parametrize('entry',ENTRIES)
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_termination(termination,monkeypatch,entry,marker):
    c=termination;c.db.set_setting('main_menu_inline_enabled','1');req=stored(c,'single');rid=req['id']
    status='pending_review' if entry in ('reject','reason_rejected') else 'awaiting_bot_info' if entry=='cancel' else 'awaiting_payment_review'
    c.db.set_reseller_request_status(rid,status,reviewed_by=None)
    sibling=c.db.create_reseller_request(6102,0,'sibling',0,'fixed_product',c.sibling,2)
    reason_entry=entry.startswith('reason_');terminal=entry[7:] if reason_entry else 'payment_rejected' if entry=='payreject' else 'rejected'
    data={'keep':7}
    if reason_entry:data.update(resreq_reject_id=rid,resreq_reject_status=terminal)
    initial_state='AdminResellerRequestFlow:waiting_reject_reason' if reason_entry else 'preserved'
    async def scenario():
        contexts={uid:FSMContext(storage=c.storage,key=StorageKey(bot_id=77,chat_id=uid,user_id=uid)) for uid in (9001,OWNER,6102)}
        for uid,ctx in contexts.items():
            await ctx.set_state(initial_state if uid==9001 else 'ResellerRequestFlow:waiting_bot_token');await ctx.set_data(data if uid==9001 else {'resreq_request_id':rid if uid==OWNER else sibling,'keep':uid})
        c.before_fsm=c.fsms();c.trace.clear();c.events.clear();c.effects.clear()
        class Message(FakeMessage):
            async def answer(self,text,**kw):c.record('prompt',self.chat.id,text,kw);return await super().answer(text,**kw)
            async def edit_text(self,text,**kw):c.record('edit',self.chat.id,text,kw);return await super().edit_text(text,**kw)
        message=Message(c.log,9001,from_user=FakeUser(9001),text='  '+REASON+'  ')
        message.bot=c.bot
        common=dict(bot=c.bot,state=contexts[9001],raw_state=initial_state,dispatcher=SimpleNamespace(storage=c.storage))
        if reason_entry:return await c.router.propagate_event('message',message,**common)
        callback={'reject':'resreq_reject','payreject':'resreq_payreject','cancel':'resreq_admin_cancel'}[entry]
        return await c.router.propagate_event('callback_query',FakeCallbackQuery(c.log,FakeUser(9001),f'{callback}:{rid}',message),**common)
    if marker == 'native':
        real = c.db.get_product
        def native(pid):
            row = real(pid)
            assert isinstance(row, sqlite3.Row), 'native product representation at termination boundary'
            assert 'service_kind' not in row.keys(), 'native product is unmarked'
            return row
        monkeypatch.setattr(c.db, 'get_product', native)
        native(c.p)
    else:
        project(c,monkeypatch,marker)
    before=dump(c.db);snap=c.snapshot()
    asyncio.run(scenario())
    if marker=='composite':
        assert all(t[0]=='prompt' and 'composite' in t[2].lower() for t in c.trace), 'composite termination reached own FSM/SQL/audit/prompt/notice'
        assert c.fsms()==c.before_fsm and dump(c.db)==before, 'composite termination changed persisted state'
        assert c.events==[] and c.effects==[], 'composite termination reached status effect'
        assert any('composite' in (e.text or '').lower() and (reason_entry or e.show_alert) for e in c.log.events), 'explicit termination composite refusal'
        return
    final=c.snapshot();assert final['requests'][1]==snap['requests'][1], 'termination sibling SQL retained'
    assert c.fsms()[6102]==c.before_fsm[6102], 'termination sibling FSM retained'
    # FSMContext.clear delegates to real set_state(None) then set_data({}).
    # Check that nested real call explicitly before comparing caller-level edges.
    nested=[]
    for i,t in enumerate(c.trace):
        if t[0]=='fsm_clear':
            assert c.trace[i+1][0:4]==('fsm_set_state',t[1],(),{'state':None}), 'real clear delegates selected state reset'
            nested.append(i+1)
    trace=[t for i,t in enumerate(c.trace) if i not in nested];names=[t[0] for t in trace]
    if entry in ('reject','payreject'):
        expected={**data,'resreq_reject_id':rid,'resreq_reject_status':terminal}
        assert names==['fsm_update_data','fsm_set_state','prompt'], 'reject data before state before prompt'
        assert trace[0][1:4]==(9001,(),{'resreq_reject_id':rid,'resreq_reject_status':terminal}), 'exact reject entry selector/status'
        assert trace[1][1]==9001 and str(trace[1][2][0].state)=='AdminResellerRequestFlow:waiting_reject_reason'
        assert c.fsms()[9001]==('AdminResellerRequestFlow:waiting_reject_reason',expected)
        assert trace[2][1:4]==(9001,'دلیل رد '+('درخواست' if entry=='reject' else 'پرداخت')+' را بنویسید (برای کاربر ارسال می‌شود):',{})
        assert trace[2][-1][9001]==c.fsms()[9001], 'reason prompt observes reject FSM'
        assert final==snap and c.fsms()[OWNER]==c.before_fsm[OWNER]
        return
    target=final['requests'][0]
    wanted='cancelled' if entry=='cancel' else terminal
    assert (target['id'],target['status'],target['reviewed_by'],target['reject_reason'])==(rid,wanted,9001,None if entry=='cancel' else REASON), 'exact termination status reason reviewer target'
    if reason_entry:
        assert names==['fsm_clear','reject_reseller_request','log_admin_action','prompt','notice','notice'], 'reason clear before reject before audit before publication'
        assert trace[0][1:4]==(9001,(),{}), 'reason selected admin clear'
        assert trace[1][1:3]==((rid,terminal,9001,REASON),{}), 'exact reject SQL arguments'
        assert trace[1][-1][9001]==(None,{}), 'clear before rejection SQL'
        assert trace[2][1:3]==((9001,'reseller_request_reject',f'درخواست #{rid} | کاربر {OWNER} | وضعیت: {terminal} | دلیل: {REASON}'),{})
        assert trace[3][1:4]==(9001,'✅ ثبت شد و به کاربر اطلاع داده شد.',{})
        label='درخواست نمایندگی' if terminal=='rejected' else 'پرداخت درخواست نمایندگی'
        assert trace[4][1:4]==(OWNER,f'❌ متاسفانه {label} شما (#{rid}) رد شد.\n\nدلیل: {REASON}',{}), 'exact rejection customer publication'
        assert c.fsms()[9001]==(None,{}) and c.fsms()[OWNER]==c.before_fsm[OWNER]
    else:
        assert names==['admin_cancel_reseller_request','fsm_clear','log_admin_action','notice','notice','edit'], 'cancel SQL before requester clear before audit notice list'
        assert trace[0][1:3]==((rid,9001),{}), 'exact cancellation SQL selector actor'
        assert trace[1][1:4]==(OWNER,(),{}), 'cancel selected requester clear'
        assert trace[1][-2]['requests'][0]==target, 'cancel SQL before actual requester clear'
        assert trace[2][1:3]==((9001,'reseller_request_admin_cancel',f'درخواست #{rid} | کاربر {OWNER}'),{})
        assert c.fsms()[OWNER]==(None,{}) and c.fsms()[9001]==c.before_fsm[9001]
        assert trace[2][-1][OWNER]==(None,{}), 'cancel clear before audit'
        assert trace[3][1:4]==(OWNER,f'⚪️ درخواست نمایندگی شما (#{rid}) توسط مدیریت کنسل شد.',{}), 'exact cancel recipient notice'
        assert trace[5][1]==9001 and trace[5][2]==f'📋 درخواست‌های باز نمایندگی (1 مورد):\n\n✅ درخواست #{rid} کنسل شد.'
        callbacks=[b.callback_data for row in trace[5][3]['reply_markup'].inline_keyboard for b in row]
        assert f'resreq_admin_cancel:{sibling}' in callbacks and f'resreq_admin_cancel:{rid}' not in callbacks, 'coherent remaining open requests menu'
    menu=trace[5] if reason_entry else trace[4]
    assert menu[1:3]==(OWNER,'📋 منو:') and menu[3]['reply_markup'] is not None, 'exact customer menu recipient/payload'
    for t in trace[2:]:assert t[-2]['requests'][0]==target, 'termination SQL before audit and notices'
    assert final['credit']==snap['credit'] and final['logs']==snap['logs']


def test_nonfixed_termination(termination,monkeypatch):
    # Reuse the exact assertions with a real nonfixed selected request; no new
    # policy for volume/commission, and unrelated composites remain permitted.
    real=stored
    def volume(c,shape):return real(c,shape,volume=True)
    monkeypatch.setitem(test_termination.__globals__,'stored',volume)
    test_termination(termination,monkeypatch,'cancel','unrelated')


@pytest.mark.parametrize('entry', ['reject', 'payreject', 'reason_payment_rejected', 'cancel'])
def test_native_termination(termination, monkeypatch, entry):
    test_termination(termination, monkeypatch, entry, 'native')
