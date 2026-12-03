"""R55: actual registered check_c2c selected typed invoice before global expiry."""
import asyncio
from datetime import datetime
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import handlers_user
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_card_status_guards import DONE,REVIEW,PENDING
USER=5101
NEGATIVES=('stock_product','custom_target','custom_product','pool_target','pool_product','request_target','request_product')
CONTROLS=('stock_pending','stock_stale','stock_completed','stock_review','custom_legacy','pool_legacy','fixed_legacy','wallet_collision','unrelated_order','unrelated_request','nonfixed','custom_null','foreign')
CASES=[('card',m) for m in (*NEGATIVES,*CONTROLS)]
class Clock(datetime):
 @classmethod
 def utcnow(cls):return cls(2026,12,3,12)

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_card_status(tmp_path,monkeypatch,caplog,entry,mode):
 monkeypatch.setattr(database,'datetime',Clock)
 db=database.Database(str(tmp_path/'tenant.db'));db.init_db(9001)
 for uid in (USER,USER+1):db.add_or_update_user(uid,f'u{uid}','U')
 sid=db.add_panel_server('Synthetic','marzban','https://panel.example.invalid','synthetic','synthetic')
 cat=db.add_category('Ordinary');stock=db.add_product(cat,'Stock',1000);supply=db.add_product(cat,'Supply',1000);other=db.add_product(cat,'Unrelated',1000)
 db.add_configs(stock,['https://secret.example.invalid/pool'])
 cp=db.create_custom_config_product('SECRET-custom',sid,flat_price_per_gb=1000)
 cc=db.add_custom_config(USER,sid,'selected',10,30,'https://secret.example.invalid/custom',product_id=None if mode=='custom_null' else cp)
 with db._get_conn() as conn:
  pool=conn.execute('SELECT id FROM configs LIMIT 1').fetchone()[0];conn.execute('UPDATE configs SET is_used=1,assigned_user_id=? WHERE id=?',(USER,pool))
 db.create_order(USER,other,1000)
 branch='custom' if mode.startswith('custom') else 'pool' if mode.startswith('pool') else 'stock'
 oid=db.create_renewal_order(USER,'custom' if branch=='custom' else 'config',cc if branch=='custom' else pool,'full',20,30,900) if branch!='stock' else db.create_order(USER,stock,900)
 db.create_reseller_request(USER,10,'Ordinary freeform')
 rid=db.create_reseller_request(USER,0,'Selected fixed',supply_model='fixed_product',supply_product_id=supply,supply_qty=3,bot_choice='none');assert oid==rid
 unrelated=db.create_reseller_request(USER,0,'Unrelated fixed',supply_model='fixed_product',supply_product_id=other,supply_qty=1,bot_choice='none')
 if mode=='nonfixed':
  with db._get_conn() as conn:conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(rid,))
 for name in ('get_order','get_product','get_custom_config_product','get_custom_config_owned','get_config_by_id','get_reseller_request'):
  real=getattr(db,name)
  def project(*a,_name=name,_real=real,**kw):
   row=_real(*a,**kw)
   if row is None:return None
   v=dict(row);v.pop('service_kind',None);ident=a[0]
   marked=(_name=='get_product' and ident==stock and mode in ('stock_product','wallet_collision','foreign')) or (_name=='get_custom_config_owned' and ident==cc and mode=='custom_target') or (_name=='get_custom_config_product' and ident==cp and mode=='custom_product') or (_name=='get_config_by_id' and ident==pool and mode=='pool_target') or (_name=='get_product' and ident==stock and mode=='pool_product') or (_name=='get_reseller_request' and ident==rid and mode=='request_target') or (_name=='get_product' and ident==supply and mode in ('request_product','nonfixed','wallet_collision')) or (_name=='get_order' and ident==oid and mode=='unrelated_order') or (_name=='get_reseller_request' and ident==unrelated and mode=='unrelated_request')
   if marked:v['service_kind']='composite'
   return v
  monkeypatch.setattr(db,name,project)
 card=db.create_card_to_card_card('SYNTHETIC-CARD','Synthetic','Synthetic')
 sibling=db.create_card_to_card_invoice(card,'wallet_topup',oid,USER+1,200,201,'2000-01-01')
 future=db.create_card_to_card_invoice(card,'wallet_topup',oid,USER,200,202,'2999-01-01')
 terminal=db.create_card_to_card_invoice(card,'wallet_topup',999,USER,200,203,'2000-01-01')
 with db._get_conn() as conn:conn.execute("UPDATE card_to_card_invoices SET status='completed' WHERE id=?",(terminal,))
 kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request' if mode in ('request_target','request_product','fixed_legacy','unrelated_order','unrelated_request','nonfixed') else 'order'
 status='completed' if mode=='stock_completed' else 'manual_review' if mode=='stock_review' else 'pending'
 stale=mode in NEGATIVES or mode in ('stock_stale','stock_completed','stock_review','wallet_collision','foreign')
 iid=db.create_card_to_card_invoice(card,kind,rid if kind=='reseller_request' else oid,USER,900,901,'2000-01-01' if stale else '2999-01-01');assert iid!=oid and iid!=rid
 with db._get_conn() as conn:conn.execute('UPDATE card_to_card_invoices SET status=? WHERE id=?',(status,iid))
 def invoices():
  with db._get_conn() as conn:return {r['id']:dict(r) for r in conn.execute('SELECT * FROM card_to_card_invoices ORDER BY id')}
 before=dump(db);before_rows=invoices();events=[];reads=[]
 real_read=db.get_card_to_card_invoice
 def read(selected_id):reads.append(selected_id);events.append(('read',selected_id,invoices()));return real_read(selected_id)
 monkeypatch.setattr(db,'get_card_to_card_invoice',read)
 real_expire=db.expire_stale_card_to_card_invoices
 def expiry():events.append(('expire',invoices()));return real_expire()
 monkeypatch.setattr(db,'expire_stale_card_to_card_invoices',expiry)
 class Call(FakeCallbackQuery):
  async def answer(self,text=None,show_alert=None,**kw):
   events.append(('answer',self.from_user.id,text,show_alert,invoices()));return await super().answer(text,show_alert,**kw)
 actor=USER+1 if mode=='foreign' else USER;log=TelegramLog();call=Call(log,FakeUser(actor),f'check_c2c:{iid}',FakeMessage(log,actor))
 async def invoke():
  router=handlers_user.create_user_router(db,is_main_bot=True);registered=[h for h in router.callback_query.handlers if h.callback.__name__=='cb_check_card_auto'];assert len(registered)==1
  ok,_=await registered[0].check(call);assert ok,'actual selected card registered filter accepts exact invoice payload'
  await registered[0].callback(call)
 try:
  asyncio.run(invoke())
  if mode in NEGATIVES:
   assert dump(db)==before and not any(e[0]=='expire' for e in events),'selected card admission before global stale expiry with full SQL unchanged'
   assert reads==[iid],'selected card refusal uses selected invoice id'
   assert len(log.events)==1 and log.events[0].kind=='callback_answer' and events[-1][1]==USER and log.events[0].show_alert and log.events[0].text=='composite_unsupported','explicit selected card refusal to owner'
   assert not any(v in str(log.events)+caplog.text for v in ('SECRET-custom','https://secret','SYNTHETIC-CARD')),'selected card secret-free refusal'
   return
  if mode=='foreign':
   assert dump(db)==before and reads==[iid] and [e[0] for e in events]==['read','answer'],'foreign selected card before expiry'
   assert log.events[0].text=='فاکتور یافت نشد.' and 'composite' not in str(log.events).lower(),'foreign selected card opaque refusal'
   return
  expected={k:dict(v) for k,v in before_rows.items()}
  expected[sibling].update(status='manual_review',updated_at=Clock.utcnow().isoformat())
  if stale and status=='pending':expected[iid].update(status='manual_review',updated_at=Clock.utcnow().isoformat())
  assert invoices()==expected,'selected card exact invoice amount status and eligible sibling flags retained'
  assert reads==[iid,iid],'selected card re-read SAME invoice payload id after expiry'
  assert [e[0] for e in events]==['read','expire','read','answer'],'selected card expiry and selected re-read before positive publication'
  assert events[0][2]==events[1][1]==before_rows and events[2][2]==events[3][-1]==expected,'selected card exact SQL state at every publication boundary'
  response=DONE if status=='completed' else REVIEW if status=='manual_review' or stale else PENDING
  assert len(log.events)==1 and log.events[0].kind=='callback_answer' and events[-1][1]==USER and log.events[0].show_alert and log.events[0].text==response,'selected card exact owner status response'
  # Expiry changes only eligible invoice status/time; all other SQL and histories stay.
  with db._get_conn() as conn:
   for key,row in before_rows.items():conn.execute('UPDATE card_to_card_invoices SET status=?,updated_at=? WHERE id=?',(row['status'],row['updated_at'],key))
  assert dump(db)==before,'selected card all noninvoice SQL sequence wallet order request history preserved'
 finally:db.close()
