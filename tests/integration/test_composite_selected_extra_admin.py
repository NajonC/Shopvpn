"""R51/R52 actual nested loader/listing and registered authorized invoice decisions."""
import asyncio,inspect
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from aiogram import Router
import extra_gateway_admin as admin
import extra_gateway_payment as egp
from tests.integration.test_composite_selected_extra_request_sql import request_sql,seed,rows,add,BUYER,OWNER,Clock
from tests.integration.test_composite_selected_extra_payable import non_invoice
from tests.integration.test_composite_ai_catalog_legacy import dump
MODES=('protected','legacy','unrelated_order','wallet_collision','unrelated_request','nonfixed')
CASES=[(e,m) for e in ('loader','list','view','cancel','check') for m in MODES]+[('list_outside','protected')]
TEXT='selected admin verified result';PROGRESS='در حال بررسی...';CANCEL='✅ فاکتور لغو و حذف شد.'
STATUS={'pending':'🟠 در انتظار','expired':'🔴 منقضی‌شده','completed':'🟢 تکمیل‌شده'}
KIND={'wallet_topup':'👛 شارژ کیف پول','reseller_request':'🏪 هزینه نمایندگی'}
def buttons(markup):return [[(b.text,b.callback_data,b.url) for b in row] for row in markup.inline_keyboard]
def list_keyboard(state,ids):
    meta=egp.registry.GATEWAYS['zarinpal'];out=[]
    for i in ids:
        r=state[i];line=[(f"{STATUS[r['status']]} | {meta['icon']} {meta['title']} | {KIND[r['kind']]} #{r['ref_id']} | {r['amount_toman']:,}",f'view_xgw_invoice:{i}',None)]
        if r['status']=='pending':line += [('🔄',f'check_xgw_invoice:{i}',None),('❌',f'cancel_xgw_invoice:{i}',None)]
        out.append(line)
    return out+[[('🔄 بروزرسانی','adm_xgw_payments:zarinpal',None)],[('⬅️ بازگشت','adm_cat:daily',None)]]

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_extra_admin(request_sql,monkeypatch,caplog,entry,mode):
    c=request_sql;db=c.db;seed(c,mode)
    if mode=='nonfixed':
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.selected,))
            conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(c.rid,))
    fresh=dict(created='2026-12-03 12:00:00',updated='2026-12-03T12:00:00')
    sibling=add(c,'wallet_topup',c.rid,**fresh);kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request'
    iid=add(c,kind,c.rid,**fresh);old_terminal=stale=ordinary_terminal=None
    listing=entry in ('loader','list','list_outside')
    if listing:
        with db._get_conn() as conn:conn.execute("UPDATE extra_gateway_invoices SET created_at='2026-11-01 00:00:00',updated_at='2026-11-01T00:00:00' WHERE id=?",(iid,))
        old_terminal=add(c,kind,c.rid,'completed',updated='2026-11-01T00:00:00')
        stale=add(c,'wallet_topup',c.rid)
        ordinary_terminal=add(c,'wallet_topup',c.rid,'completed',updated='2026-11-01T00:00:00')
        if entry=='list_outside':
            for _ in range(51):add(c,'wallet_topup',c.rid,**fresh)
    before=rows(c);snapshot=dump(db);selected=before[iid];events=[];reads=[];actor=SimpleNamespace(id=OWNER)
    expired={i:dict(r) for i,r in before.items()};after={i:dict(r) for i,r in before.items()}
    if listing:
        expire_ids=[stale]+([] if mode=='protected' else [iid]);remove=[ordinary_terminal]+([] if mode=='protected' else [old_terminal])
        for i in expire_ids:expired[i].update(status='expired',updated_at=Clock.utcnow().isoformat())
        after={i:r for i,r in expired.items() if i not in remove}
    elif entry=='cancel' and mode!='protected':after.pop(iid)
    real_read=db.get_extra_invoice
    def read(*a,**kw):reads.append((a,kw));return real_read(*a,**kw)
    monkeypatch.setattr(db,'get_extra_invoice',read)
    for method,label in [('expire_stale_extra_invoices','expire'),('purge_old_extra_invoices','purge'),('list_extra_invoices','list')]:
        real=getattr(db,method)
        def observe(*a,_real=real,_label=label,**kw):
            result=_real(*a,**kw);event=(_label,a,kw,rows(c));events.append(event+([r['id'] for r in result],) if _label=='list' else event);return result
        monkeypatch.setattr(db,method,observe)
    real_cancel=db.cancel_and_delete_extra_invoice
    def cancel(*a,**kw):
        events.append(('delete',a,kw,rows(c)))
        # A correct downstream DB guard must not hide earlier callback deletion.
        if mode=='protected':
            with db._get_conn() as conn:conn.execute('DELETE FROM extra_gateway_invoices WHERE id=?',(a[0],))
        else:return real_cancel(*a,**kw)
    monkeypatch.setattr(db,'cancel_and_delete_extra_invoice',cancel)
    async def notifier(*a):events.append(('notify',a))
    monkeypatch.setitem(egp._order_notifiers,id(db),notifier)
    class Bot:
        async def send_message(self,recipient,text,**kw):events.append(('bot_send',recipient,text,kw,rows(c)))
    bot=Bot()
    async def process(*a,**kw):
        events.append(('process',len(a),a[0] is db,a[1] is bot,dict(a[2]),kw,egp._order_notifiers.get(id(a[0])) is notifier,rows(c)));return 'verified_now',TEXT
    monkeypatch.setattr(egp,'process_invoice',process)
    class Message:
        chat=SimpleNamespace(id=OWNER);from_user=actor
        async def answer(self,text,**kw):events.append(('message',self.chat.id,text,kw,rows(c)))
    message=Message()
    async def answer(text=None,**kw):events.append(('answer',OWNER,text,kw,rows(c)))
    data='adm_xgw_payments:zarinpal' if listing else f'{entry}_xgw_invoice:{iid}'
    call=SimpleNamespace(from_user=actor,data=data,message=message,answer=answer)
    def access(uid):events.append(('actor',uid));return uid==OWNER
    async def replace(target,text,**kw):events.append(('render',target is call,getattr(getattr(target,'from_user',None),'id',None),getattr(getattr(getattr(target,'message',None),'chat',None),'id',None),text,buttons(kw['reply_markup']),rows(c)))
    async def unused(*a,**kw):raise AssertionError('unassigned admin settings effect')
    def callback_id(data,prefix):
        assert data.startswith(prefix+':');return int(data.split(':')[1])
    async def invoke():
        router=Router();admin.register(router,db,True,access,access,unused,replace,unused,callback_id)
        name='cb_xgw_payments' if listing else f'cb_{entry}_xgw_invoice';handlers=[h for h in router.callback_query.handlers if h.callback.__name__==name];assert len(handlers)==1,'actual selected admin registered callback exists'
        if entry=='loader':
            show=inspect.getclosurevars(handlers[0].callback).nonlocals['_show_invoices'];load=inspect.getclosurevars(show).nonlocals['_load_invoices'];return await load('zarinpal')
        accepted,_=await handlers[0].check(call);assert accepted,'actual selected admin callback filter accepts payload'
        return await handlers[0].callback(call,bot) if entry=='check' else await handlers[0].callback(call)
    result=asyncio.run(invoke())
    def visible(state):return sorted([i for i,r in state.items() if r['gateway']=='zarinpal' and not(mode=='protected' and r['kind']=='reseller_request' and r['ref_id']==c.rid)],reverse=True)[:50]
    def house(state,expired_state):return [('expire',(),{},expired_state),('purge',(7,),{},state),('list',(50,'zarinpal'),{},state,visible(state))]
    meta=egp.registry.GATEWAYS['zarinpal'];list_text=f"{meta['icon']} پرداخت‌های {meta['title']}\n\nاین پرداخت‌ها به‌صورت خودکار تایید می‌شوند و در بخش سفارش‌ها/شارژهای دستی نمایش داده نمی‌شوند."
    if entry=='loader':
        assert rows(c)==after,'selected admin loader protects global SQL expiry purge and selected listing'
        assert [dict(r) for r in result]==[after[i] for i in visible(after)] and events==house(after,expired),'selected direct loader exact expire purge7 list50key and native SQL rows'
    elif entry in ('list','list_outside'):
        if mode=='protected':
            assert rows(c)==before and not any(e[0] in ('expire','purge') for e in events),'selected admin mixed listing refuses before global housekeeping even outside page'
            alerts=[e for e in events if e[0]=='answer' and e[3].get('show_alert')]
            assert len(alerts)==1 and 'composite' in str(alerts[0]).lower(),'explicit selected admin mixed listing composite alert'
            assert events[0]==('actor',OWNER) and events[1]==alerts[0] and alerts[0][1]==OWNER and alerts[0][-1]==before,'selected listing alert before allowed controls'
            expected=[('actor',OWNER),alerts[0],('list',(50,'zarinpal'),{},before,visible(before)),('render',True,OWNER,OWNER,list_text,list_keyboard(before,visible(before)),before),('answer',OWNER,None,{},before)]
            assert events==expected,'selected mixed list exact allowed IDs order controls and admin recipient'
            if entry=='list_outside':assert iid not in visible(before) and len(visible(before))==50,'protected eligible invoice lies beyond visible page'
        else:
            expected=[('actor',OWNER),*house(after,expired),('render',True,OWNER,OWNER,list_text,list_keyboard(after,visible(after)),after),('answer',OWNER,None,{},after)]
            assert events==expected,'permitted admin listing exact housekeeping then allowed controls and admin recipient'
            assert rows(c)==after,'selected allowed admin exact persisted invoice write set'
    elif mode=='protected':
        assert rows(c)==before and not any(e[0] in ('render','delete','process','message','bot_send','expire','purge','list') or(e[0]=='answer' and e[2]==PROGRESS) for e in events),'selected admin refusal before render delete acknowledgment and verification'
        assert len(events)==2 and events[0]==('actor',OWNER) and events[1][0:2]==('answer',OWNER) and events[1][3]=={'show_alert':True} and 'composite' in str(events[1][2]).lower(),'explicit selected admin decision refusal to authorized actor'
        public=str([e[2] for e in events if e[0]=='answer'])+caplog.text
        assert 'remote-' not in public and 'https://' not in public
    elif entry=='view':
        text=f"{meta['icon']} فاکتور {meta['title']} #{iid}\n{KIND[kind]}: #{c.rid}\n👤 کاربر: {BUYER}\n💰 مبلغ: 900 تومان\n💳 مبلغ قابل پرداخت: 901 تومان\n🔖 شناسه درگاه: remote-{c.rid}\n📌 وضعیت: 🟠 در انتظار\n🕐 ایجاد: {selected['created_at']}"
        kb=[[('🔗 باز کردن فاکتور',None,selected['payment_url'])],[('🔄 بررسی وضعیت',f'check_xgw_invoice:{iid}',None)],[('❌ لغو و حذف فاکتور',f'cancel_xgw_invoice:{iid}',None)],[('⬅️ بازگشت','adm_xgw_payments:zarinpal',None)]]
        assert events==[('actor',OWNER),('render',True,OWNER,OWNER,text,kb,before),('answer',OWNER,None,{},before)],'permitted selected admin view exact amount reference controls actor then acknowledgment'
        assert rows(c)==before
    elif entry=='cancel':
        expected=[('actor',OWNER),('delete',(iid,),{},before),('answer',OWNER,CANCEL,{},after),*house(after,after),('render',True,OWNER,OWNER,list_text,list_keyboard(after,visible(after)),after)]
        assert events==expected,'permitted selected admin cancel actual selected delete before success then exact gateway refresh'
        assert rows(c)==after,'selected allowed admin exact persisted invoice write set'
    else:
        assert events==[('actor',OWNER),('answer',OWNER,PROGRESS,{},before),('process',3,True,True,selected,{},True,before),('message',OWNER,TEXT,{},before)],'permitted selected admin check exact acknowledgment processor invoice bot notifier then admin result'
        assert rows(c)==before
    if entry in ('view','cancel','check') and mode!='protected':assert reads==[((iid,),{})],'selected admin lookup uses exact callback invoice id'
    assert non_invoice(dump(db))==non_invoice(snapshot),'admin invoice entries retain request order wallet history and sequences'
