"""B03/P06: actual user pay/cancel dispatch and independently stored menu."""
import asyncio
import inspect
import json
import pytest
from tests._harness.legacy_bot import FakeMessage,FakeUser,FakeCallbackQuery,TelegramLog,find_handler
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,project,stored,OWNER
import handlers_user

@pytest.fixture
def user_request(initial_supply,monkeypatch):
    c=initial_supply;c.reads=[];c.observed=[]
    c.router=handlers_user.create_user_router(c.db,is_main_bot=True)
    c.menu=inspect.getclosurevars(find_handler(c.router,'callback_query','reseller_request_pay')).nonlocals['_send_reseller_payment_menu']
    for name in ['get_effective_reseller_payment_methods','get_reseller_tier']:
        real=getattr(c.db,name)
        def observe(*args,_name=name,_real=real,**kw):
            c.reads.append((_name,args,kw));return _real(*args,**kw)
        monkeypatch.setattr(c.db,name,observe)
    class Log(TelegramLog):
        def record(self,e):
            c.observed.append((e,c.snapshot(),list(c.reads)));super().record(e)
    c.log=Log()
    return c

def prepare(c,monkeypatch,marker,status):
    c.db.update_reseller_tier('gold',is_enabled=1)
    c.db.set_setting('card_to_card_enabled','1')
    methods=[m for m in c.db.get_payment_methods_catalog(True) if m['key']!='wallet'];assert methods
    c.method=methods[0]['key'];c.label=methods[0]['label']
    req=stored(c,'single',volume=marker in ('volume','commission'))
    c.tier='bronze' if marker=='commission' else None if marker=='volume' else 'gold'
    with c.db._get_conn() as conn:
        conn.execute('UPDATE reseller_requests SET tier_code=?,status=?,price_toman=12000,payment_methods=? WHERE id=?',(c.tier,status,json.dumps([c.method]),req['id']))
    sibling=c.db.create_reseller_request(6102,0,'sibling',0,'fixed_product',c.sibling,2)
    c.db.set_reseller_request_status(sibling,status)
    project(c,monkeypatch,marker);c.events.clear();c.effects.clear();c.messages.clear();c.reads.clear()
    return dict(c.db.get_reseller_request(req['id']))

def enter(c,entry,req):
    async def scenario():
        msg=FakeMessage(c.log,OWNER,from_user=FakeUser(OWNER),text='Synthetic request menu')
        if entry=='menu':return await c.menu(msg,c.db.get_reseller_request(req['id']))
        call=FakeCallbackQuery(c.log,FakeUser(OWNER),f"resreq_{'pay' if entry=='pay' else 'cancel'}:{req['id']}",msg)
        return await c.router.propagate_event('callback_query',call,bot=c.bot)
    return asyncio.run(scenario())

def refusal(c,before):
    assert c.events==[] and c.effects==[] and c.reads==[], 'composite user caller reached own status or payment reads'
    assert c.snapshot()==before, 'composite user caller changed target or sibling SQL'
    assert c.log.events and all(e.kind in ('callback_answer','message_answer') and 'composite' in (e.text or '').lower() for e in c.log.events), 'explicit composite reason before success answer/publication'
    assert all(e.reply_markup is None for e in c.log.events), 'composite actionable menu published'
    assert all(e.kind!='callback_answer' or e.show_alert for e in c.log.events)

@pytest.mark.parametrize('entry',['pay','menu'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','volume','composite'])
def test_user_request_menu(user_request,monkeypatch,entry,marker):
    c=user_request;req=prepare(c,monkeypatch,marker,'awaiting_payment');before=c.snapshot()
    tier=dict(c.db.get_reseller_tier(c.tier)) if c.tier else None;c.reads.clear()
    enter(c,entry,req)
    if marker=='composite':refusal(c,before);return
    assert c.snapshot()==before and c.events==[] and c.effects==[], 'menu retains SQL'
    expected=[('get_effective_reseller_payment_methods',(c.db.get_reseller_request(req['id']),),{})]+([('get_reseller_tier',(c.tier,),{})] if c.tier else [])
    assert len(c.reads)==len(expected) and c.reads[0][0]=='get_effective_reseller_payment_methods'
    assert dict(c.reads[0][1][0])==dict(expected[0][1][0]) and c.reads[0][2]=={}, 'exact selected request methods read'
    assert c.reads[1:]==expected[1:], 'exact selected tier read'
    assert [e.kind for e in c.log.events]==(['callback_answer'] if entry=='pay' else [])+['message_answer'], 'answer then menu publication'
    if entry=='pay':assert c.observed[0][2]==[] and c.log.events[0].text is None, 'success answer before methods reads'
    e,snap,reads=c.observed[-1]
    label=f"{tier['icon']} {tier['title']}" if tier else 'نمایندگی'
    assert e.chat_id==OWNER and e.parse_mode=='HTML' and e.text==f'💳 <b>پرداخت هزینه {label}</b>\n\n💰 مبلغ: <b>12,000 تومان</b>\n\nروش پرداخت را انتخاب کنید:', 'exact menu recipient tier price payload'
    assert snap==before and reads==c.reads
    buttons=[(b.text,b.callback_data) for row in e.reply_markup.inline_keyboard for b in row]
    # Choice label is catalog-backed, with the actual cancellation callback retained.
    assert buttons==[(c.label,f'respay:{c.method}'),('❌ انصراف','resreq_cancel_payment')], 'exact allowed payment choices'

CASES=[(m,s) for s in ('awaiting_payment','awaiting_bot_info') for m in ('legacy',None,'unrelated','composite')]+[('volume','awaiting_payment'),('commission','awaiting_bot_info')]
@pytest.mark.parametrize('marker,status',CASES)
def test_user_request_cancel(user_request,monkeypatch,marker,status):
    c=user_request;req=prepare(c,monkeypatch,marker,status);before=c.snapshot();enter(c,'cancel',req)
    if marker=='composite':refusal(c,before);return
    assert c.reads==[] and c.effects==[]
    assert len(c.events)==1 and c.events[0][0:3]==('set_reseller_request_status',(req['id'],'cancelled'),{}), 'exact selected cancellation target status'
    snap=c.snapshot();assert snap['requests'][0]['status']=='cancelled'
    expected=dict(before['requests'][0],status='cancelled')
    expected['updated_at']=snap['requests'][0]['updated_at']
    assert snap['requests'][0]==expected and snap['requests'][1:]==before['requests'][1:], 'selected cancellation and sibling retention'
    assert snap['audits']==before['audits'] and snap['fsm']==before['fsm'] and snap['credit']==before['credit'] and snap['logs']==before['logs']
    assert [e.kind for e in c.log.events]==['edit_text','callback_answer'], 'status then edit then success answer'
    edit,at_edit,_=c.observed[0]
    assert at_edit==snap, 'cancelled status committed before edit'
    assert edit.chat_id==OWNER and edit.text=='Synthetic request menu\n\n❌ انصراف داده شد.' and edit.reply_markup is None, 'exact cancellation message recipient'
    assert c.log.events[-1].text is None and not c.log.events[-1].show_alert
