"""R56: independent registered customer admission before progress and provider effects."""
import asyncio,importlib
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database,handlers_user
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog
from tests.integration.test_composite_ai_catalog_legacy import dump
USER=5101
NEGATIVES=('stock_order','stock_product','custom_target','custom_product','pool_target','pool_product','request_target','request_product')
CONTROLS=('stock_paid','topup_paid','custom_legacy','pool_legacy','fixed_legacy','custom_collision','pool_collision','wallet_collision','request_collision','nonfixed','custom_null')
CASES=[(p,m) for p in ('abangateway','blupal','noapay') for m in (*NEGATIVES,*CONTROLS)]
CHECK='در حال بررسی وضعیت پرداخت...'
PENDING='⏳ هنوز واریزی برای این فاکتور تایید نشده. کمی صبر کن و دوباره بررسی کن.'
PRIOR='✅ این سفارش قبلاً بررسی و تحویل داده شده است.'

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{p}-{m}' for p,m in CASES])
def test_selected_provider_status(tmp_path,monkeypatch,caplog,entry,mode):
 db=database.Database(str(tmp_path/'tenant.db'));db.init_db(9001)
 for uid in (USER,USER+1):db.add_or_update_user(uid,f'u{uid}','U')
 sid=db.add_panel_server('Synthetic','marzban','https://panel.example.invalid','synthetic','synthetic')
 cat=db.add_category('Ordinary');stock=db.add_product(cat,'Stock',900);supply=db.add_product(cat,'Supply',900)
 db.add_configs(stock,['https://secret.example.invalid/pool'])
 cp=db.create_custom_config_product('SECRET-custom',sid,flat_price_per_gb=1000)
 cc=db.add_custom_config(USER,sid,'selected',10,30,'https://secret.example.invalid/custom',product_id=None if mode=='custom_null' else cp)
 with db._get_conn() as conn:
  pool=conn.execute('SELECT id FROM configs').fetchone()[0];conn.execute('UPDATE configs SET is_used=1,assigned_user_id=? WHERE id=?',(USER,pool))
 db.create_order(USER,supply,900)
 custom=mode.startswith('custom');pool_branch=mode.startswith('pool')
 oid=db.create_renewal_order(USER,'custom' if custom else 'config',cc if custom else pool,'full',20,30,900) if custom or pool_branch else db.create_order(USER,stock,900)
 db.create_reseller_request(USER,10,'Freeform')
 rid=db.create_reseller_request(USER,0,'Selected fixed',supply_model='fixed_product',supply_product_id=supply,supply_qty=3,bot_choice='none');assert oid==rid
 topup=db.create_topup(USER,321)
 # wallet ref collides with a protected ordinary order; actual topup is independent.
 assert topup!=oid
 db.create_topup(USER,321);topup=oid
 if mode=='nonfixed':
  with db._get_conn() as conn:conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(rid,))
 with db._get_conn() as conn:conn.execute("UPDATE orders SET status='approved' WHERE id=?",(oid,))
 for name in ('get_order','get_product','get_custom_config_product','get_custom_config_owned','get_config_by_id','get_reseller_request'):
  real=getattr(db,name)
  def project(*a,_name=name,_real=real,**kw):
   row=_real(*a,**kw)
   if row is None:return None
   v=dict(row);v.pop('service_kind',None);i=a[0]
   marked=(_name=='get_order' and i==oid and mode in ('stock_order','wallet_collision','request_collision')) or (_name=='get_product' and i==stock and mode in ('stock_product','custom_collision')) or (_name=='get_custom_config_owned' and i==cc and mode=='custom_target') or (_name=='get_custom_config_product' and i==cp and mode in ('custom_product','pool_collision')) or (_name=='get_config_by_id' and i==pool and mode=='pool_target') or (_name=='get_product' and i==stock and mode=='pool_product') or (_name=='get_reseller_request' and i==rid and mode=='request_target') or (_name=='get_product' and i==supply and mode in ('request_product','nonfixed'))
   if marked:v['service_kind']='composite'
   return v
  monkeypatch.setattr(db,name,project)
 payment=importlib.import_module(entry+'_payment');client=importlib.import_module(entry+'_client');db.set_setting(entry+'_api_key','synthetic-key')
 kind='wallet_topup' if mode in ('topup_paid','wallet_collision') else 'reseller_request' if mode in ('request_target','request_product','fixed_legacy','request_collision','nonfixed') else 'order'
 create=getattr(db,'create_'+entry+'_invoice');read=getattr(db,'get_'+entry+'_invoice')
 other=create('synthetic-decoy','wallet_topup',999,USER+1,200,20)
 third=create('synthetic-third','wallet_topup',999,USER,200,20)
 iid=create('synthetic-selected',kind,topup if kind=='wallet_topup' else rid if kind=='reseller_request' else oid,USER,321 if kind=='wallet_topup' else 900,33 if kind=='wallet_topup' else 90);assert iid!=oid
 invoice=dict(read(iid));topup_before=dict(db.get_topup(topup));before=dump(db);other_before=dict(read(other));third_before=dict(read(third));wallet=db.get_wallet_credit(USER);events=[]
 paid=mode in ('stock_paid','topup_paid','wallet_collision','request_target','request_product')
 remote_status=('completed' if entry=='noapay' else 'PAID' if entry=='blupal' else 'paid') if paid else ('NEW' if entry=='blupal' else 'new')
 async def remote(key,external):events.append(('remote',key,external,dict(read(iid))));return {'status':remote_status}
 async def verify(key,external):events.append(('provider_verify',key,external,dict(read(iid))))
 monkeypatch.setattr(client,'get_invoice',remote)
 if entry=='abangateway':monkeypatch.setattr(client,'verify_invoice',verify)
 actual=payment.try_verify_and_finalize
 async def observe(db_arg,row):
  events.append(('verify',db_arg is db,dict(row)));return await actual(db_arg,row)
 monkeypatch.setattr(payment,'try_verify_and_finalize',observe)
 for name in ('finalize_paid_order','finalize_paid_topup'):
  actual_fn=getattr(payment,name)
  async def finalize(*a,_name=name,_fn=actual_fn,**kw):
   events.append((_name,a[0] is db,a[2] if _name=='finalize_paid_order' else a[1],a[1] is bot if _name=='finalize_paid_order' else None,kw,dict(read(iid))))
   return await _fn(*a,**kw)
  monkeypatch.setattr(payment,name,finalize)
 log=TelegramLog();bot=SimpleNamespace()
 class Message(FakeMessage):
  async def answer(self,text=None,**kw):events.append(('message',self.chat.id,text,dict(read(iid)),db.get_wallet_credit(USER)));return await super().answer(text,**kw)
 class Call(FakeCallbackQuery):
  async def answer(self,text=None,show_alert=None,**kw):events.append(('answer',self.from_user.id,text,show_alert,dict(read(iid))));return await super().answer(text,show_alert,**kw)
 prefix='check_aban' if entry=='abangateway' else 'check_'+entry
 call=Call(log,FakeUser(USER),f'{prefix}:{iid}',Message(log,USER))
 async def invoke():
  router=handlers_user.create_user_router(db,is_main_bot=True);h,=[h for h in router.callback_query.handlers if h.callback.__name__=='cb_check_'+entry];ok,_=await h.check(call);assert ok,'actual registered provider filter'
  await h.callback(call,bot)
 try:
  asyncio.run(invoke())
  if mode in NEGATIVES:
   assert dump(db)==before and [e[0] for e in events]==['answer'],'selected provider admission before progress verifier status and fulfillment'
   assert events[0][1:4]==(USER,'composite_unsupported',True),'explicit selected provider refusal to owner'
   assert not any(x in str(log.events)+caplog.text for x in ('SECRET-custom','https://secret','synthetic-key','synthetic-selected')),'selected provider secret-free refusal'
   return
  expected_invoice={**invoice}
  if paid:expected_invoice['status']='completed'
  after=dict(read(iid));expected_invoice['updated_at']=after['updated_at']
  assert after==expected_invoice and dict(read(other))==other_before and dict(read(third))==third_before,'selected provider exact invoice id kind ref owner amount status siblings'
  expected_names=['answer','verify','remote']+(['provider_verify'] if paid and entry=='abangateway' else [])+(['finalize_paid_topup' if kind=='wallet_topup' else 'finalize_paid_order'] if paid else [])+['message']
  assert [e[0] for e in events]==expected_names,'selected provider publication order'
  assert events[0][1:4]==(USER,CHECK,None) and events[0][-1]==invoice,'selected provider progress before verification'
  assert events[1][1:] == (True,invoice),'selected provider exact verifier input'
  assert events[2][1:3]==('synthetic-key','synthetic-selected') and events[2][3]==invoice,'selected provider exact external identity and state'
  if paid:
   if entry=='abangateway':assert events[3][1:3]==('synthetic-key','synthetic-selected') and events[3][3]==invoice,'selected provider exact remote verify'
   final=events[-2];assert final[1:3]==(True,invoice['ref_id']) and final[-1]==after,'selected provider exact finalizer reference and completed state'
   if kind=='order':assert final[3] and set(final[4])=={'notify_admins_fn'} and callable(final[4]['notify_admins_fn']),'selected provider bot notifier binding'
  expected_text='✅ پرداخت تایید شد و 321 تومان به کیف پول کاربر اضافه شد.' if paid and kind=='wallet_topup' else PRIOR if paid else PENDING
  assert events[-1][1:4]==(USER,expected_text,after),'selected provider exact result recipient payload and state'
  assert db.get_wallet_credit(USER)==wallet+(321 if paid and kind=='wallet_topup' else 0),'selected provider exact topup credit'
  if paid and kind=='wallet_topup':assert db.get_topup(topup)['status']=='approved','selected provider topup approved before publication'
  # Restore only the explicitly observed invoice/topup changes to compare every other row/history/sequence.
  with db._get_conn() as conn:
   conn.execute(f'UPDATE {entry}_invoices SET status=?,updated_at=? WHERE id=?',(invoice['status'],invoice['updated_at'],iid))
   if paid and kind=='wallet_topup':
    conn.execute('UPDATE wallet_topups SET status=?,updated_at=? WHERE id=?',(topup_before['status'],topup_before['updated_at'],topup));conn.execute('UPDATE users SET referral_credit=? WHERE telegram_id=?',(wallet,USER))
  assert dump(db)==before,'selected provider unrelated SQL and history preserved'
 finally:db.close()
