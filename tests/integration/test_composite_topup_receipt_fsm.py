"""T050jf/jg: ordinary topup FSM real SQL, registered caller and partial persistence."""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.integration.test_composite_pending_order_receipt import receipt_db, OWNER, OTHER, add
from tests.integration.test_composite_order_receipt_fallback import tables
from tests._harness.legacy_bot import FakeFile, FakeUser, find_handler

OK='✅ درخواست شارژ کیف پول شما برای بررسی ارسال شد. پس از تایید ادمین، مبلغ به کیف پول شما اضافه می‌شود.'
INVALID='درخواست معتبر یافت نشد. لطفاً دوباره از منو شروع کنید.'
MEDIA='لطفاً عکس یا فایل رسید پرداخت را ارسال کنید.'
METHODS=['create_topup','set_topup_receipt','get_user','list_admins','set_topup_admin_message']

def prepare(c,mp,media='photo',admins=2,amount=1234):
    c.events=[];c.sent=[];c.answers=[];c.fault=None;c.data={'topup_amount':amount};c.cleared=False
    c.foreign=c.db.create_topup(OTHER,7)
    # An unrelated composite order must never ban an ordinary legacy wallet topup.
    oid=add(c)
    with c.raw() as conn:conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(oid,))
    c.admins=[9001,9002][:admins]
    if not admins:
        with c.raw() as conn:conn.execute('DELETE FROM admins')
        c.db._invalidate_admin_cache()
    if admins==2:c.db.add_admin(9002)
    c.menu=object();c.inline=object();c.review=object()
    for name,marker in [('menu_for_user','menu'),('inline_menu_for_user','inline'),('topup_review_kb','review')]:
        def keyboard(*a,_marker=marker):
            c.events.append((_marker,a))
            if c.fault==_marker:raise RuntimeError('synthetic FSM fault')
            return getattr(c,_marker)
        mp.setattr(handlers_user.kb,name,keyboard)
    for name in METHODS:
        old=getattr(c.db,name)
        def wrapped(*a,_name=name,_old=old,**kw):
            c.events.append((_name,a))
            if c.fault==_name:raise RuntimeError('synthetic FSM fault')
            return _old(*a,**kw)
        mp.setattr(c.db,name,wrapped)
    async def get_data():
        c.events.append(('data',))
        if c.fault=='data':raise RuntimeError('synthetic FSM fault')
        return dict(c.data)
    async def clear():
        c.events.append(('clear',))
        if c.fault=='clear':raise RuntimeError('synthetic FSM fault')
        c.data.clear();c.cleared=True
    class Message:
        from_user=FakeUser(OWNER)
        photo=[FakeFile('small'),FakeFile('synthetic-photo')] if media in ['photo','both'] else None
        document=FakeFile('synthetic-document') if media in ['document','both'] else None
        async def answer(self,text,**kw):
            c.events.append(('answer',text));c.answers.append((text,kw))
            if c.fault=='answer' or (c.fault=='inline_answer' and text=='📋 منو:'):raise RuntimeError('synthetic FSM fault')
    class Bot:
        async def send_photo(self,*a,**kw):return await self.send('photo',*a,**kw)
        async def send_document(self,*a,**kw):return await self.send('document',*a,**kw)
        async def send(self,kind,aid,file,**kw):
            got=own(c)
            assert got[-1]['receipt_file_id']==file
            c.events.append(('send',aid));c.sent.append((kind,aid,file,kw))
            if c.fault=='send':raise RuntimeError('synthetic FSM fault')
            return SimpleNamespace(message_id=aid+100)
    c.state=SimpleNamespace(get_data=get_data,clear=clear);c.message=Message();c.bot=Bot()
    c.handler=find_handler(handlers_user.create_user_router(c.db,is_main_bot=True),'message','receive_topup_receipt')
    c.events.clear()

def own(c):
    with c.raw() as conn:return [dict(r) for r in conn.execute('SELECT * FROM wallet_topups WHERE user_id=? ORDER BY id',(OWNER,))]
def invoke(c):return asyncio.run(c.handler(c.message,c.state,c.bot))
def names(c):return [e[0] for e in c.events]
def isolate(c,before):
    after=tables(c)
    assert {k:v for k,v in before.items() if k!='wallet_topups'}=={k:v for k,v in after.items() if k!='wallet_topups'}
    assert [r for r in before['wallet_topups'] if r[1]==OTHER]==[r for r in after['wallet_topups'] if r[1]==OTHER]
    assert c.db.get_wallet_credit(OWNER)==777

def expected_trace(admins):return ['data',*METHODS[:4]]+['review','send','set_topup_admin_message']*admins+['menu','answer','inline','answer','clear']

@pytest.mark.parametrize('media',['photo','document','both'])
@pytest.mark.parametrize('admins',[0,1,2])
@pytest.mark.parametrize('amount',[1,1234])
def test_topup_fsm_effects(receipt_db,monkeypatch,media,admins,amount):
    c=receipt_db;prepare(c,monkeypatch,media,admins,amount);before=tables(c)
    invoke(c);got=own(c);assert len(got)==1;r=got[0];typ='document' if media=='document' else 'photo'
    assert r['user_id']==OWNER and r['amount']==amount and r['status']=='pending'
    assert r['receipt_file_id']=='synthetic-'+typ and r['receipt_type']==typ
    assert (r['admin_chat_id'],r['admin_message_id'])==((c.admins[-1],c.admins[-1]+100) if admins else (None,None))
    assert r['created_at'] and c.cleared and c.data=={}
    assert c.answers==[(OK,{'reply_markup':c.menu}),('📋 منو:',{'reply_markup':c.inline})]
    caption=f"👛 درخواست شارژ کیف پول #{r['id']}\n👤 کاربر: Buyer (@buyer)\n🆔 آیدی عددی: {OWNER}\n💰 مبلغ: {amount:,} تومان"
    assert c.sent==[(typ,aid,'synthetic-'+typ,dict(caption=caption,reply_markup=c.review)) for aid in c.admins]
    assert names(c)==expected_trace(admins)
    assert ('create_topup',(OWNER,amount)) in c.events
    assert ('set_topup_receipt',(r['id'],'synthetic-'+typ,typ)) in c.events
    assert [e[1] for e in c.events if e[0]=='set_topup_admin_message']==[(r['id'],aid,aid+100) for aid in c.admins]
    isolate(c,before)
    c.events.clear();c.answers.clear();c.sent.clear();frozen=tables(c);invoke(c)
    assert tables(c)==frozen and c.answers==[(INVALID,{})] and names(c)==['data','answer','clear']

@pytest.mark.parametrize('amount',[None,0,'',False])
def test_missing_amount_clears_without_effects(receipt_db,monkeypatch,amount):
    c=receipt_db;prepare(c,monkeypatch,amount=amount);before=tables(c);invoke(c)
    assert tables(c)==before and names(c)==['data','answer','clear'] and c.cleared and c.answers==[(INVALID,{})]

def test_no_media_preserves_state_and_rows(receipt_db,monkeypatch):
    c=receipt_db;prepare(c,monkeypatch);c.message.photo=None;before=tables(c)
    for _ in range(2):
        c.events.clear();c.answers.clear();invoke(c)
        assert names(c)==['data','answer'] and c.answers==[(MEDIA,{})] and not c.cleared and c.data=={'topup_amount':1234} and tables(c)==before

@pytest.mark.parametrize('media',['photo','document'])
@pytest.mark.parametrize('fault',['data',*METHODS,'review','send','menu','answer','inline','inline_answer','clear'])
def test_topup_fault_retention_and_fresh_retry(receipt_db,monkeypatch,caplog,media,fault):
    c=receipt_db;prepare(c,monkeypatch,media);before=tables(c);c.fault=fault
    if fault in ['send','review']:invoke(c)  # real notification wrapper swallows RuntimeError
    else:
        with pytest.raises(RuntimeError,match='^synthetic FSM fault$'):invoke(c)
    created=fault not in ['data','create_topup'];stored=created and fault!='set_topup_receipt'
    got=own(c);assert len(got)==int(created)
    if created:
        r=got[0];assert r['user_id']==OWNER and r['amount']==1234 and r['status']=='pending'
        assert r['receipt_file_id']==('synthetic-'+media if stored else None)
        assert r['receipt_type']==(media if stored else 'photo')
        saved=fault in ['menu','answer','inline','inline_answer','clear']
        assert (r['admin_chat_id'],r['admin_message_id'])==((9002,9102) if saved else (None,None))
    trace=expected_trace(2)
    if fault in ['send','review']:
        trace=['data',*METHODS[:4]]+(['review','send'] if fault=='send' else ['review'])*2+['menu','answer','inline','answer','clear']
        assert 'synthetic FSM fault' in caplog.text and c.cleared
    else:
        event={'inline_answer':'answer'}.get(fault,fault)
        pos=(len(trace)-2 if fault=='inline_answer' else trace.index(event))
        trace=trace[:pos+1];assert not c.cleared and c.data=={'topup_amount':1234}
    assert names(c)==trace;isolate(c,before)
    retained=[dict(r) for r in got];c.fault=None;c.events.clear();c.answers.clear();c.sent.clear();invoke(c)
    if fault in ['send','review']:
        assert own(c)==retained and c.answers==[(INVALID,{})]
    else:
        assert len(own(c))==int(created)+1 and own(c)[:int(created)]==retained and c.cleared
        assert c.answers[0][0]==OK
