"""R67 real blupal SQL: exact eligibility, protected bytes and selected ID.

Only optional synthetic order discriminator DDL and frozen UTC clock are supplied.
No provider service, admin caller or typed-association multiplication.
"""
from datetime import datetime, timedelta
import logging
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.integration.test_composite_ai_catalog_legacy import dump

class Clock(datetime):
 @classmethod
 def utcnow(cls):return cls(2026,12,4,12)
NOW=Clock.utcnow().isoformat();CUTOFF=(Clock.utcnow()-timedelta(days=7)).isoformat()
OLD='2026-11-01T00:00:00';FUTURE='2027-01-01T00:00:00'
EXPIRE_CUTOFF=(Clock.utcnow()-timedelta(hours=1)).isoformat()
PREDICATES={}
for status in ('new','pending'):
 for age,created in [('past','2026-12-04T10:59:59'),('equal',EXPIRE_CUTOFF),('future','2026-12-04T11:00:01'),('null',None)]:
  PREDICATES['expire_'+status+'_'+age]=(status,created,OLD,age=='past')
for status in ('completed','error'):
 PREDICATES['expire_'+status+'_past']=(status,'2026-12-04T10:59:59',OLD,False)
for status in ('completed','expired','cancelled','error'):
 PREDICATES['purge_'+status+'_old']=(status,OLD,OLD,True)
for name,created,updated,eligible in [('null_old',OLD,None,True),('old_updated_new_created',NOW,OLD,True),('new_updated',OLD,NOW,False),('equal_updated',OLD,CUTOFF,False),('future_updated',OLD,FUTURE,False),('null_equal_created',CUTOFF,None,False)]:
 PREDICATES['purge_'+name]=('completed',created,updated,eligible)
for status in ('new','pending','failed','paid','mismatch'):
 PREDICATES['purge_'+status+'_old']=(status,OLD,OLD,False)
for status in ('new','completed'):
 PREDICATES['cancel_'+status]=(status,OLD,OLD,True)
CASES=[(entry,mode) for entry in PREDICATES for mode in ('protected','legacy','wallet_collision')]
MISSING={entry+'-protected' for entry,p in PREDICATES.items() if p[-1]}

def rows(db):
 with db._get_conn() as conn:return {r['id']:dict(r) for r in conn.execute('SELECT * FROM blupal_invoices ORDER BY id')}

@pytest.mark.parametrize('entry,mode',CASES,ids=[e+'-'+m for e,m in CASES])
def test_blupal_maintenance(tmp_path,monkeypatch,caplog,entry,mode):
 monkeypatch.setattr(database,'datetime',Clock)
 db=database.Database(str(tmp_path/'blupal.db'));db.init_db(9001)
 try:
  db.add_or_update_user(5101,'buyer','Buyer');db.add_or_update_user(5102,'other','Other')
  cat=db.add_category('Ordinary');pid=db.add_product(cat,'Ordinary stock',900)
  selected=db.create_order(5101,pid,900);allowed=db.create_order(5102,pid,900)
  with db._get_conn() as conn:
   conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
   conn.execute('UPDATE orders SET service_kind=? WHERE id=?',('composite' if mode!='legacy' else 'legacy',selected))
   # Keep invoice ID disjoint from every typed reference/order ID.
   conn.execute("INSERT INTO blupal_invoices(id,invoice_id,kind,ref_id,user_id,amount_toman,amount_rial,status,created_at,updated_at) VALUES(100,'untouched','wallet_topup',999,5102,17,170,'new',?,?)",(NOW,NOW))
  status,created,updated,eligible=PREDICATES[entry]
  def add(txn,kind,ref,user):
   iid=db.create_blupal_invoice(txn,kind,ref,user,900,9000,9900,'https://pay.example.invalid/'+txn)
   with db._get_conn() as conn:conn.execute('UPDATE blupal_invoices SET status=?,created_at=?,updated_at=? WHERE id=?',(status,created,updated,iid))
   assert iid not in (selected,allowed)
   return iid
  chosen=add('selected','wallet_topup' if mode=='wallet_collision' else 'order',selected,5101)
  sibling=add('ordinary','order',allowed,5102)
  before=rows(db);snapshot=dump(db);expected={i:dict(r) for i,r in before.items()}
  protected=mode=='protected' and eligible
  affected=[sibling]+([] if mode=='protected' else [chosen]) if eligible else []
  if entry.startswith('expire'):
   for i in affected:expected[i].update(status='expired',updated_at=NOW)
  elif entry.startswith('purge'):
   for i in affected:del expected[i]
  elif not protected:del expected[chosen]
  caplog.set_level(logging.WARNING);error=None;result=None
  try:
   if entry.startswith('expire'):result=db.expire_stale_blupal_invoices()
   elif entry.startswith('purge'):result=db.purge_old_blupal_invoices(days=7)
   else:result=db.cancel_and_delete_blupal_invoice(chosen)
  except ValueError as exc:error=str(exc)
  assert rows(db)==expected,'blupal maintenance exact eligibility selection protected bytes timestamps updated_at'
  if protected:
   if entry.startswith('cancel'):assert error is not None and 'composite' in error.lower(),'blupal selected cancel explicit refusal before DELETE'
   else:assert error is None and 'composite_unsupported' in caplog.text,'blupal eligible bulk explicit protected reason'
  else:assert error is None and result is None,'blupal ordinary wallet and ineligible paths stay permitted'
  assert [x for x in dump(db) if not x.startswith('INSERT INTO "blupal_invoices"')]==[x for x in snapshot if not x.startswith('INSERT INTO "blupal_invoices"')],'blupal maintenance preserves all noninvoice history sequence and order bytes'
 finally:db.close()
