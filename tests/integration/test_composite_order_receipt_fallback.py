"""T050jd/je independent registered no-FSM topup receipt fallback, real SQL/effects."""
import asyncio
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_pending_order_receipt import receipt_db,OWNER,OTHER,add,row,invoice
from tests._harness.legacy_bot import FakeFile,FakeUser,find_handler
import handlers_user

OK='✅ رسید شما برای بررسی ارسال شد. پس از تایید ادمین، کانفیگ برای شما ارسال خواهد شد.'
ERROR='⚠️ در ثبت رسید شما خطایی رخ داد. لطفاً دوباره تلاش کنید یا با پشتیبانی تماس بگیرید.'
MISSING='❌ رسید شما ثبت نشد.\nدلیل: هیچ سفارش یا درخواست شارژ در انتظار رسیدی برای شما پیدا نشد (احتمالاً ارتباط قطع شده بود یا قبلاً بررسی شده است).\n\nلطفاً دوباره از منوی اصلی همان مسیر خرید یا شارژ کیف پول را طی کنید و رسید را مجدداً ارسال کنید.'
METHODS=['get_open_reseller_request','get_latest_pending_order_awaiting_receipt','set_order_receipt','get_order','get_product','get_user','list_admins','set_order_admin_message','get_latest_pending_topup_awaiting_receipt']

def tables(c):
    with c.raw() as conn:
        names=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {n:[tuple(r) for r in conn.execute('SELECT * FROM "'+n+'" ORDER BY 1')] for n in names}

def prepare(c,mp,media='photo',admins=2,amount=1234,scenario=None):
    c.tid=add(c,amount=amount);c.sibling=add(c,OTHER);c.events=[];c.sent=[];c.answers=[];c.fault=scenario;c.state_value=None
    c.admins=[9001,9002][:admins]
    if admins==0:
        with c.raw() as conn:conn.execute('DELETE FROM admins')
        c.db._invalidate_admin_cache()
    if admins==2:c.db.add_admin(9002)
    # Real keyboard construction is outside this packet; sentinel markup pins caller routing.
    c.menu=object();c.inline=object();c.review=object()
    mp.setattr(handlers_user.kb,'menu_for_user',lambda db,uid,main:(c.events.append(('menu',uid,main)),c.menu)[1])
    mp.setattr(handlers_user.kb,'inline_menu_for_user',lambda db,uid,main:(c.events.append(('inline',uid,main)),c.inline)[1])
    mp.setattr(handlers_user.kb,'order_review_kb',lambda tid:(c.events.append(('review',tid)),c.review)[1])
    for name in METHODS:
        old=getattr(c.db,name)
        def wrapped(*a,_name=name,_old=old,**kw):
            c.events.append((_name,a,kw))
            if c.fault==_name:raise RuntimeError('synthetic fallback fault')
            return _old(*a,**kw)
        mp.setattr(c.db,name,wrapped)
    class Message:
        from_user=FakeUser(OWNER)
        photo=[FakeFile('small'),FakeFile('synthetic-photo')] if media in ['photo','both'] else None
        document=FakeFile('synthetic-document') if media in ['document','both'] else None
        async def answer(self,text,**kw):
            c.events.append(('answer',text));c.answers.append((text,kw))
            if c.fault=='answer':raise RuntimeError('synthetic fallback fault')
    class Bot:
        async def send_photo(self,*a,**kw):return await self.send('photo',*a,**kw)
        async def send_document(self,*a,**kw):return await self.send('document',*a,**kw)
        async def send(self,kind,aid,file_id,**kw):
            assert row(c,c.tid)['receipt_file_id']==('synthetic-document' if media=='document' else 'synthetic-photo')
            c.events.append(('send',aid));c.sent.append((kind,aid,file_id,kw))
            if c.fault=='send':raise RuntimeError('synthetic fallback fault')
            return SimpleNamespace(message_id=aid+100)
    async def get_state():c.events.append(('state',));return c.state_value
    c.state=SimpleNamespace(get_state=get_state);c.message=Message();c.bot=Bot()
    c.handler=find_handler(handlers_user.create_user_router(c.db,is_main_bot=True),'message','reseller_request_receipt_catch')
    c.events.clear()

def invoke(c):return asyncio.run(c.handler(c.message,c.state,c.bot))

def isolation(c,before):
    after=tables(c)
    assert {k:v for k,v in after.items() if k!='orders'}=={k:v for k,v in before.items() if k!='orders'}
    assert [r for r in after['orders'] if r[0]!=c.tid]==[r for r in before['orders'] if r[0]!=c.tid]
    assert c.db.get_wallet_credit(OWNER)==777

def calls(c):return [e[0] for e in c.events]

def repeat(c,found=False):
    c.fault=None;c.events.clear();c.sent.clear();c.answers.clear();before=tables(c)
    invoke(c)
    assert c.answers[0][0]==(OK if found else MISSING)
    if not found:assert not c.sent and tables(c)==before and calls(c)==['state',METHODS[0],METHODS[1],METHODS[-1],'menu','answer','inline','answer']


@pytest.mark.parametrize('media',['photo','document','both'])
@pytest.mark.parametrize('admins',[0,1,2])
@pytest.mark.parametrize('amount',[1,1234])
def test_actual_order_fallback_persists_then_notifies_repeat(receipt_db,monkeypatch,media,admins,amount):
    c=receipt_db;prepare(c,monkeypatch,media,admins,amount);before=tables(c);initial=row(c,c.tid)
    invoke(c);typ='document' if media=='document' else 'photo';file='synthetic-'+typ
    expected={**initial,'receipt_file_id':file,'receipt_type':typ}
    if admins:expected.update(admin_chat_id=c.admins[-1],admin_message_id=c.admins[-1]+100)
    assert row(c,c.tid)==expected
    assert c.answers==[(OK,{'reply_markup':c.menu}),('📋 منو:',{'reply_markup':c.inline})]
    caption=f"🧾 سفارش #{c.tid}\n👤 کاربر: Buyer (@buyer)\n🆔 آیدی عددی: {OWNER}\n📦 محصول: Synthetic\n💰 قیمت پایه: {amount:,} تومان\n💵 مبلغ قابل پرداخت: {amount:,} تومان"
    assert c.sent==[(typ,aid,file,dict(caption=caption,reply_markup=c.review)) for aid in c.admins]
    assert calls(c)==['state',*METHODS[:6],'review','list_admins']+['send','set_order_admin_message']*admins+['menu','answer','inline','answer']
    assert ('get_latest_pending_order_awaiting_receipt',(OWNER,),{}) in c.events
    assert ('set_order_receipt',(c.tid,file,typ),{}) in c.events
    assert ('get_order',(c.tid,),{}) in c.events and ('get_product',(c.pid,),{}) in c.events
    assert [e[1] for e in c.events if e[0]=='set_order_admin_message']==[(c.tid,aid,aid+100) for aid in c.admins]
    isolation(c,before);repeat(c)

@pytest.mark.parametrize('gate',['fsm','no_media','crypto','terminal','received','foreign','empty'])
def test_order_fallback_admission_no_effects(receipt_db,monkeypatch,gate):
    c=receipt_db;prepare(c,monkeypatch)
    if gate=='fsm':c.state_value='synthetic-state'
    if gate=='no_media':c.message.photo=None;c.message.document=None
    if gate=='crypto':invoice(c,c.tid)
    with c.raw() as conn:
        if gate=='terminal':conn.execute("UPDATE orders SET status='approved' WHERE id=?",(c.tid,))
        if gate=='received':conn.execute("UPDATE orders SET receipt_file_id='old' WHERE id=?",(c.tid,))
        if gate=='foreign':conn.execute('UPDATE orders SET user_id=? WHERE id=?',(OTHER,c.tid))
        if gate=='empty':conn.execute('DELETE FROM orders WHERE id=?',(c.tid,))
    before=tables(c)
    for _ in range(2):
        c.events.clear();c.answers.clear();invoke(c)
        assert tables(c)==before and not c.sent
        assert calls(c)==(['state'] if gate=='fsm' else ['state','get_open_reseller_request'] if gate=='no_media' else ['state',METHODS[0],METHODS[1],METHODS[-1],'menu','answer','inline','answer'])
        assert c.answers==([] if gate in ['fsm','no_media'] else [(MISSING,{'reply_markup':c.menu}),('📋 منو:',{'reply_markup':c.inline})])

@pytest.mark.parametrize('media',['photo','document'])
@pytest.mark.parametrize('fault',['get_open_reseller_request','get_latest_pending_order_awaiting_receipt','set_order_receipt','get_order','get_product','get_user','list_admins','set_order_admin_message','send','answer'])
def test_order_fallback_fault_persistence_fresh_retry(receipt_db,monkeypatch,caplog,media,fault):
    c=receipt_db;prepare(c,monkeypatch,media,scenario=fault);before=tables(c);initial=row(c,c.tid)
    if fault in ['get_open_reseller_request','answer']:
        with pytest.raises(RuntimeError,match='^synthetic fallback fault$'):invoke(c)
    else:invoke(c)
    persisted=fault not in METHODS[:3]
    expected={**initial}
    if persisted:expected.update(receipt_file_id='synthetic-'+media,receipt_type=media)
    if fault=='answer':expected.update(admin_chat_id=9002,admin_message_id=9102)
    assert row(c,c.tid)==expected;isolation(c,before)
    if fault=='get_open_reseller_request':assert calls(c)==['state','get_open_reseller_request'] and not c.answers and not c.sent
    elif fault=='get_latest_pending_order_awaiting_receipt':assert c.answers[0][0]==MISSING and not c.sent
    elif fault in METHODS[2:8]:assert c.answers==[(ERROR,{})]
    else:assert c.answers[0][0]==OK
    if fault not in ['get_open_reseller_request','answer']:assert 'synthetic fallback fault' in caplog.text
    assert len(c.sent)==(1 if fault=='set_order_admin_message' else 2 if fault in ['send','answer'] else 0)
    prefix=['state',*METHODS[:6],'review','list_admins']
    if fault in METHODS[:6]:
        expected_trace=['state',*METHODS[:METHODS.index(fault)+1]]
        if fault=='get_latest_pending_order_awaiting_receipt':expected_trace += [METHODS[-1],'menu','answer','inline','answer']
        elif fault!='get_open_reseller_request':expected_trace += ['answer']
    elif fault=='list_admins':expected_trace=prefix+['answer']
    elif fault=='set_order_admin_message':expected_trace=prefix+['send','set_order_admin_message','answer']
    elif fault=='send':expected_trace=prefix+['send','send','menu','answer','inline','answer']
    else:expected_trace=prefix+['send','set_order_admin_message']*2+['menu','answer']
    assert calls(c)==expected_trace
    # All awaited calls have completed; retry is a fresh real query after clearing the fault.
    repeat(c,found=not persisted)


def test_order_fallback_repeat_selects_older_eligible_order(receipt_db,monkeypatch):
    c=receipt_db;prepare(c,monkeypatch,admins=0);older=c.tid;latest=add(c,amount=1)
    c.tid=latest;invoke(c)
    assert row(c,latest)['receipt_file_id']=='synthetic-photo' and row(c,older)['receipt_file_id'] is None
    c.tid=older;c.events.clear();c.answers.clear();invoke(c)
    assert row(c,older)['receipt_file_id']=='synthetic-photo' and c.answers[0][0]==OK
    repeat(c)

@pytest.mark.parametrize('association',[None,'synthetic-owned-checkout','synthetic-other-checkout'])
def test_inline_composite_order_requires_explicit_link_before_effects(receipt_db,monkeypatch,association):
    c=receipt_db;prepare(c,monkeypatch)
    with c.raw() as conn:conn.execute("UPDATE orders SET service_kind='composite',composite_checkout_id=? WHERE id=?",(association,c.tid))
    before=tables(c)
    with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c)
    assert tables(c)==before and not c.sent and not c.answers
    assert calls(c)==['state',*METHODS[:2]]
