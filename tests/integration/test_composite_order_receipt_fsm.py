"""T050jh/ji: independent registered order FSM real SQL/effects and recovery."""
import asyncio
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_pending_order_receipt import receipt_db, OWNER, OTHER, row
from tests.integration.test_composite_order_receipt_fallback import prepare as fallback_prepare, tables, isolation, OK
from tests._harness.legacy_bot import find_handler
import handlers_user
INVALID='سفارش معتبر یافت نشد. لطفاً دوباره از منو شروع کنید.'
MEDIA='لطفاً عکس یا فایل رسید پرداخت را ارسال کنید.'

def prepare(c,mp,media='photo',admins=2,amount=1234):
    fallback_prepare(c,mp,media,admins,amount)
    c.data={'order_id':c.tid};c.cleared=False;c.reads=0
    old=c.db.get_order
    def read(*a,**kw):
        c.reads+=1
        if c.fault=='notify_get_order' and c.reads==2:
            c.events.append(('get_order',a,kw));raise RuntimeError('synthetic fallback fault')
        return old(*a,**kw)
    mp.setattr(c.db,'get_order',read)
    async def get_data():
        c.events.append(('data',))
        if c.fault=='data':raise RuntimeError('synthetic fallback fault')
        return dict(c.data)
    async def clear():
        c.events.append(('clear',))
        if c.fault=='clear':raise RuntimeError('synthetic fallback fault')
        c.data.clear();c.cleared=True
    # Keyboard construction is synthetic; exceptions pin the caller's commit/state boundary.
    for name,marker in [('menu_for_user','menu'),('inline_menu_for_user','inline')]:
        def keyboard(*a,_marker=marker):
            c.events.append((_marker,*a[1:]))
            if c.fault==_marker:raise RuntimeError('synthetic fallback fault')
            return getattr(c,_marker)
        mp.setattr(handlers_user.kb,name,keyboard)
    c.state=SimpleNamespace(get_data=get_data,clear=clear)
    c.handler=find_handler(handlers_user.create_user_router(c.db,is_main_bot=True),'message','receive_receipt')
    c.events.clear()

def invoke(c):return asyncio.run(c.handler(c.message,c.state,c.bot))
def names(c):return [e[0] for e in c.events]
def trace(n):return ['data','get_order','set_order_receipt','get_order','get_product','get_user','review','list_admins']+['send','set_order_admin_message']*n+['menu','answer','inline','answer','clear']
def reset(c):c.events.clear();c.sent.clear();c.answers.clear();c.reads=0;c.fault=None

@pytest.mark.parametrize('media',['photo','document','both'])
@pytest.mark.parametrize('admins',[0,1,2])
@pytest.mark.parametrize('amount',[1,1234])
def test_order_fsm_effects_and_cleared_direct_repeat(receipt_db,monkeypatch,media,admins,amount):
    c=receipt_db;prepare(c,monkeypatch,media,admins,amount);before=tables(c);initial=row(c,c.tid)
    invoke(c);typ='document' if media=='document' else 'photo';file='synthetic-'+typ
    expected={**initial,'receipt_file_id':file,'receipt_type':typ}
    if admins:expected.update(admin_chat_id=c.admins[-1],admin_message_id=c.admins[-1]+100)
    assert row(c,c.tid)==expected and c.data=={} and c.cleared
    assert c.answers==[(OK,{'reply_markup':c.menu}),('📋 منو:',{'reply_markup':c.inline})]
    caption=f"🧾 سفارش #{c.tid}\n👤 کاربر: Buyer (@buyer)\n🆔 آیدی عددی: {OWNER}\n📦 محصول: Synthetic\n💰 قیمت پایه: {amount:,} تومان\n💵 مبلغ قابل پرداخت: {amount:,} تومان"
    assert c.sent==[(typ,aid,file,dict(caption=caption,reply_markup=c.review)) for aid in c.admins]
    assert names(c)==trace(admins)
    assert [e[1] for e in c.events if e[0]=='get_order']==[(c.tid,),(c.tid,)]
    assert ('set_order_receipt',(c.tid,file,typ),{}) in c.events
    assert [e[1] for e in c.events if e[0]=='set_order_admin_message']==[(c.tid,aid,aid+100) for aid in c.admins]
    isolation(c,before);reset(c);frozen=tables(c);invoke(c)
    assert tables(c)==frozen and c.answers==[(INVALID,{})] and names(c)==['data','get_order','answer','clear']

@pytest.mark.parametrize('gate',['missing_id','missing_row','approved','rejected','processing','null_status','no_media'])
def test_order_fsm_admission_finite_edges(receipt_db,monkeypatch,gate):
    c=receipt_db;prepare(c,monkeypatch)
    if gate=='missing_id':c.data={}
    if gate=='missing_row':c.data={'order_id':c.tid+100}
    if gate=='no_media':c.message.photo=None
    if gate in ['approved','rejected','processing','null_status']:
        with c.raw() as conn:conn.execute('UPDATE orders SET status=? WHERE id=?',(None if gate=='null_status' else gate,c.tid))
    before=tables(c);invoke(c)
    assert tables(c)==before and not c.sent
    assert c.answers==[(MEDIA if gate=='no_media' else INVALID,{})]
    assert names(c)==['data','get_order','answer']+([] if gate=='no_media' else ['clear'])
    assert c.cleared==(gate!='no_media')
    if gate=='no_media':assert c.data=={'order_id':c.tid}

@pytest.mark.parametrize('media',['photo','document'])
@pytest.mark.parametrize('fault',['data','get_order','set_order_receipt','notify_get_order','get_product','get_user','list_admins','set_order_admin_message','send','menu','answer','inline','clear'])
def test_order_fsm_fault_retention_and_fresh_retry(receipt_db,monkeypatch,caplog,media,fault):
    c=receipt_db;prepare(c,monkeypatch,media);initial=row(c,c.tid);before=tables(c);c.fault=fault
    if fault=='send':invoke(c)
    else:
        with pytest.raises(RuntimeError,match='^synthetic fallback fault$'):invoke(c)
    persisted=fault not in ['data','get_order','set_order_receipt'];expected={**initial}
    if persisted:expected.update(receipt_file_id='synthetic-'+media,receipt_type=media)
    if fault in ['menu','answer','inline','clear']:expected.update(admin_chat_id=9002,admin_message_id=9102)
    assert row(c,c.tid)==expected;isolation(c,before)
    if fault=='send':
        expected_trace=trace(2);expected_trace=[e for e in expected_trace if e!='set_order_admin_message']
        assert 'synthetic fallback fault' in caplog.text and c.cleared
    else:
        full=trace(2);idx=(3 if fault=='notify_get_order' else full.index(fault));expected_trace=full[:idx+1]
        assert not c.cleared and c.data=={'order_id':c.tid}
    assert names(c)==expected_trace
    assert len(c.sent)==(1 if fault=='set_order_admin_message' else 2 if fault in ['send','menu','answer','inline','clear'] else 0)
    reset(c);invoke(c)
    if fault=='send':assert row(c,c.tid)==expected and c.answers==[(INVALID,{})]
    else:
        assert c.cleared and c.answers[0][0]==OK and len(c.sent)==2
        assert row(c,c.tid)=={**initial,'receipt_file_id':'synthetic-'+media,'receipt_type':media,'admin_chat_id':9002,'admin_message_id':9102}

@pytest.mark.parametrize('association',[None,'synthetic-owned-checkout','synthetic-other-checkout'])
def test_fsm_composite_requires_explicit_link_before_effects(receipt_db,monkeypatch,association):
    c=receipt_db;prepare(c,monkeypatch)
    with c.raw() as conn:conn.execute("UPDATE orders SET service_kind='composite',composite_checkout_id=? WHERE id=?",(association,c.tid))
    before=tables(c)
    with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c)
    assert tables(c)==before and not c.sent and not c.answers and not c.cleared
    assert names(c)==['data','get_order'] and c.data=={'order_id':c.tid}
