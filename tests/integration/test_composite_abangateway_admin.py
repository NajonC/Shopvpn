"""R66 registered abangateway admin calls: independent publication/effect observations.

Real synthetic SQL and keyboards; optional discriminator DDL and frozen UTC only.
Database maintenance coverage is a dependency, not new primary credit here.
"""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database, handlers_admin
from tests.integration.test_composite_abangateway_maintenance import Clock, NOW, OLD, FUTURE, rows
from tests.integration.test_composite_ai_catalog_legacy import dump

ADMIN=9001; BUYER=5101; OTHER=5102
STATUS={'new':'🟡 جدید','pending':'🟠 در انتظار پرداخت','completed':'🟢 تکمیل‌شده','expired':'🔴 منقضی‌شده','cancelled':'⚪️ لغوشده','error':'🔴 خطا','mismatch':'mismatch'}
LIST_TEXT='💳 پرداخت‌های آبان گیت وی\n\nاین پرداخت‌ها به‌صورت خودکار تایید می‌شوند و در بخش سفارش‌ها/شارژهای دستی نمایش داده نمی‌شوند.'
CANCEL='✅ فاکتور لغو و حذف شد.'
CASES=[('list',m) for m in ('protected','legacy','wallet_collision')]+[('list_limit','protected'),('view','protected')]+[('view',s) for s in STATUS]+[('view','wallet_collision'),('view','no_url')]+[('cancel',m) for m in ('protected','legacy','wallet_collision','completed','empty')]

def buttons(markup):return [[(b.text,b.callback_data,b.url) for b in line] for line in markup.inline_keyboard]
def list_buttons(state,ids):
 out=[]
 for i in ids:
  r=state[i];kind='سفارش' if r['kind']=='order' else 'شارژ کیف پول'
  line=[(f"{STATUS[r['status']]} | {kind} #{r['ref_id']} | {r['amount_toman']:,} تومان",f'view_abangateway_invoice:{i}',None)]
  if r['status'] in ('new','pending'):
   line.append(('🔄 بررسی',f'check_abangateway_invoice:{i}',None))
   line.append(('❌ لغو',f'cancel_abangateway_invoice:{i}',None))
  out.append(line)
 return out+[[('🔄 بروزرسانی','adm_abangateway_payments',None)],[('⬅️ بازگشت','adm_cat:daily',None)]]

@pytest.mark.parametrize('entry,mode',CASES,ids=[e+'-'+m for e,m in CASES])
def test_abangateway_admin(tmp_path,monkeypatch,caplog,entry,mode):
 monkeypatch.setattr(database,'datetime',Clock)
 db=database.Database(str(tmp_path/'admin.db'));db.init_db(ADMIN)
 try:
  for uid in (BUYER,OTHER):db.add_or_update_user(uid,str(uid),'User')
  cat=db.add_category('Ordinary');pid=db.add_product(cat,'Stock',900)
  protected_order=db.create_order(BUYER,pid,900);ordinary_order=db.create_order(OTHER,pid,900)
  with db._get_conn() as conn:
   conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
   conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(protected_order,))
   conn.execute("INSERT INTO abangateway_invoices(id,invoice_id,kind,ref_id,user_id,amount_toman,amount_rial,status,expires_at,created_at,updated_at) VALUES(100,'decoy','wallet_topup',999,5102,17,170,'new',?,?,?)",(FUTURE,NOW,NOW))
  def add(txn,kind,ref,user,status='pending',old=False,url=True):
   i=db.create_abangateway_invoice(txn,kind,ref,user,900,9000,9900,'https://pay.example.invalid/'+txn if url else None)
   with db._get_conn() as conn:conn.execute('UPDATE abangateway_invoices SET status=?,created_at=?,updated_at=?,expires_at=? WHERE id=?',(status,OLD if old else NOW,OLD if old else NOW,OLD if old else FUTURE,i))
   assert i not in (protected_order,ordinary_order)
   return i
  listing=entry.startswith('list');protected=mode=='protected'
  iid=add('selected','wallet_topup' if mode=='wallet_collision' else 'order',protected_order if protected or mode=='wallet_collision' else ordinary_order,BUYER if protected or mode=='wallet_collision' else OTHER,mode if mode in STATUS else 'pending',url=mode!='no_url')
  expired=purged=old_protected=stale_protected=None
  if listing or entry=='cancel' and mode not in ('protected','empty'):
   old_protected=add('protected-old','order',protected_order,BUYER,'completed',True)
   stale_protected=add('protected-stale','order',protected_order,BUYER,'pending',True)
   expired=add('ordinary-stale','order',ordinary_order,OTHER,'new',True)
   purged=add('ordinary-old','order',ordinary_order,OTHER,'completed',True)
  if entry=='list_limit':
   for n in range(51):add('page-'+str(n),'wallet_topup',999,OTHER)
  if mode=='empty':
   with db._get_conn() as conn:conn.execute('DELETE FROM abangateway_invoices WHERE id<>?',(iid,))
  before=rows(db);snapshot=dump(db);selected=before[iid];events=[];reads=[]
  real_read=db.get_abangateway_invoice
  def read(*a,**kw):reads.append((a,kw));return real_read(*a,**kw)
  monkeypatch.setattr(db,'get_abangateway_invoice',read)
  for method,label in [('expire_stale_abangateway_invoices','expire'),('purge_old_abangateway_invoices','purge'),('get_abangateway_invoices','list'),('cancel_and_delete_abangateway_invoice','delete')]:
   real=getattr(db,method)
   def observe(*a,_real=real,_label=label,**kw):
    events.append((_label,a,kw,rows(db)))
    return _real(*a,**kw)
   monkeypatch.setattr(db,method,observe)
  actor=SimpleNamespace(id=ADMIN)
  class Message:
   chat=SimpleNamespace(id=ADMIN)
   async def edit_text(self,text,**kw):events.append(('edit',self.chat.id,text,buttons(kw['reply_markup']),rows(db)))
  async def answer(text=None,**kw):events.append(('answer',ADMIN,text,kw,rows(db)))
  prefix='adm_abangateway_payments' if listing else ('view' if entry=='view' else 'cancel')+'_abangateway_invoice'
  call=SimpleNamespace(from_user=actor,data=prefix if listing else prefix+':'+str(iid),message=Message(),answer=answer)
  async def invoke():
   router=handlers_admin.create_admin_router(db,is_main_bot=True)
   name='cb_admin_abangateway_payments' if listing else 'cb_'+entry+'_abangateway_invoice'
   h,=[h for h in router.callback_query.handlers if h.callback.__name__==name]
   ok,_=await h.check(call);assert ok,'registered abangateway admin filter accepts exact payload'
   try:await h.callback(call)
   except ValueError as exc:events.append(('downstream_refusal',str(exc),rows(db)))
  asyncio.run(invoke())
  after={i:dict(r) for i,r in before.items()};post_delete={i:dict(r) for i,r in before.items()}
  if entry=='cancel' and not protected:post_delete.pop(iid);after.pop(iid)
  if expired is not None:
   after[expired].update(status='expired',updated_at=NOW);after.pop(purged)
  post_expire={i:dict(r) for i,r in post_delete.items()}
  if expired is not None:post_expire[expired].update(status='expired',updated_at=NOW)
  def visible(state):
   # Read dependency remains ORDER BY id DESC LIMIT 50, then caller excludes.
   return [i for i in sorted(state,reverse=True)[:50] if not(state[i]['kind']=='order' and state[i]['ref_id']==protected_order)]
  if not listing and protected:
   assert rows(db)==before and len(events)==1 and events[0][0]=='answer','abangateway admin selected refusal before publication DELETE success or maintenance'
   assert events[0][1:4]==(ADMIN,'composite_unsupported',{'show_alert':True}) and events[0][-1]==before,'abangateway admin explicit selected refusal without invoice secrets'
  elif entry=='view':
   kind='🧾 سفارش' if selected['kind']=='order' else '👛 شارژ کیف پول'
   text=f"💳 فاکتور آبان گیت وی #{iid}\n{kind}: #{selected['ref_id']}\n👤 کاربر: {selected['user_id']}\n💰 مبلغ: 900 تومان\n📌 وضعیت: {STATUS[selected['status']]}\n🕐 ایجاد: {selected['created_at']}\n⌛ انقضا: {selected['expires_at']}"
   kb=[]
   if selected['status'] in ('new','pending'):
    if selected['payment_url']:kb.append([('🔗 باز کردن فاکتور',None,selected['payment_url'])])
    kb.append([('🔄 بررسی وضعیت',f'check_abangateway_invoice:{iid}',None)])
    kb.append([('❌ لغو و حذف فاکتور',f'cancel_abangateway_invoice:{iid}',None)])
   kb.append([('⬅️ بازگشت به پرداخت‌های آبان گیت وی','adm_abangateway_payments',None)])
   assert events==[('edit',ADMIN,text,kb,before),('answer',ADMIN,None,{},before)] and rows(db)==before,'abangateway admin allowed view exact selected owner ref amount status keyboard before answer'
  else:
   house=[('expire',(),{},post_delete),('purge',(),{'days':7},post_expire),('list',(50,),{},after)]
   ids=visible(after)
   if ids:
    render=('edit',ADMIN,LIST_TEXT,list_buttons(after,ids),after)
   else:render=('edit',ADMIN,'💳 پرداخت‌های آبان گیت وی\n\nهیچ پرداخت آبان گیت‌وی‌ای ثبت نشده است.',[[('⬅️ بازگشت','adm_cat:daily',None)]],after)
   expected=house+[render,('answer',ADMIN,None,{},after)] if listing else [('delete',(iid,),{},before),('answer',ADMIN,CANCEL,{},post_delete),*house,render]
   assert events==expected and rows(db)==after,'abangateway admin exact housekeeping deletion acknowledgment refresh order and eligible controls'
   if listing or mode not in ('protected','empty'):
    assert old_protected in rows(db) and rows(db)[old_protected]==before[old_protected] and rows(db)[stale_protected]==before[stale_protected],'abangateway admin retains unrelated eligible composite including updated_at'
   if entry=='list_limit':assert len(ids)==50 and iid not in ids,'abangateway admin real fifty row dependency limit retained'
   if listing and entry!='list_limit':assert any(r.funcName=='cb_admin_abangateway_payments' and r.getMessage()=='composite_unsupported' for r in caplog.records),'abangateway admin mixed exclusion explicit diagnostic at caller'
  if not listing:assert reads[0]==((iid,),{}),'abangateway admin first selected read exact callback invoice ID'
  assert [s for s in dump(db) if not s.startswith('INSERT INTO "abangateway_invoices"')]==[s for s in snapshot if not s.startswith('INSERT INTO "abangateway_invoices"')],'abangateway admin all noninvoice bytes histories sequences preserved'
 finally:db.close()
