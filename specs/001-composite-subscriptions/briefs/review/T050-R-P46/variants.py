"""R69 minimal executable real-SQL reference; H mutants retain date/status predicates."""
from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parent.parent/'T050-R-P34/variants.py';spec=importlib.util.spec_from_file_location('p34',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
HELPER=m.HELPER.replace('_p34_blocked_invoice','_p46_blocked_invoice');once=m.once;change=m.change
SOURCES=['database.py'];EXPECT={}
BOUND='noapay maintenance exact eligibility selection protected bytes timestamps updated_at'
EXPIRE="status IN ('new','pending','opened') AND created_at < ?"
PURGE="status IN ('completed','expired','rejected') AND COALESCE(updated_at, created_at) < ?"
PROTECTED='''        protected = [row["id"] for row in candidates if _p46_blocked_invoice(self, row)]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported")
'''
def bulk(func,predicate,update):
 clock='now = datetime.utcnow().isoformat()\n        cutoff = (datetime.utcnow() - timedelta(minutes=65)).isoformat()' if update else 'cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()'
 value='cutoff'
 sql="UPDATE noapay_invoices SET status='expired', updated_at=? WHERE " if update else 'DELETE FROM noapay_invoices WHERE '
 params='(now, cutoff, *protected)' if update else '(cutoff, *protected)'
 return f'''    def {func}(self{'' if update else ', days: int = 7'}):
        {clock}
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM noapay_invoices WHERE {predicate}", ({value},)).fetchall()
{PROTECTED}        slots = ",".join("?" for _ in protected) or "0"
        with self._get_conn() as conn:
            conn.execute("{sql}{predicate}" + " AND (id NOT IN (" + slots + "))", {params})
'''
CANCEL='''    def cancel_and_delete_noapay_invoice(self, id_: int):
        invoice = self.get_noapay_invoice(id_)
        if invoice is not None and _p46_blocked_invoice(self, invoice):
            raise ValueError("composite_unsupported")
        with self._get_conn() as conn:
            conn.execute("DELETE FROM noapay_invoices WHERE id=?", (id_,))
'''
def boundary(s,a,b):
 count=1 if a.startswith('timedelta') else 2
 assert s.count(a)==count,(a,s.count(a),count)
 return s.replace(a,b)

def variants(source):
 ref=HELPER+source
 for func,pred,update in [('expire_stale_noapay_invoices',EXPIRE,True),('purge_old_noapay_invoices',PURGE,False)]:ref=change(ref,func,lambda s:bulk(func,pred,update))
 ref=change(ref,'cancel_and_delete_noapay_invoice',lambda s:CANCEL);yield 'reference',ref
 for entry,func,case in [('expire','expire_stale_noapay_invoices','expire_new_past'),('purge','purge_old_noapay_invoices','purge_completed_old'),('cancel','cancel_and_delete_noapay_invoice','cancel_new')]:
  def emit(key,a,b,mode='protected',reason=BOUND,where=func):
   text=change(ref,where,lambda s:once(s,a,b));name=entry+'_'+key;EXPECT[name]=[(case,mode,reason)];return name,text
  if entry!='cancel':
   # Parentheses keep BOTH original status/date constraints operative.
   yield emit('omit_scope','" AND (id NOT IN ("','" AND (1 OR id NOT IN ("')
   yield emit('invert_scope','" AND (id NOT IN ("','" AND (id IN ("')
   yield emit('reason','"composite_unsupported"','"unavailable"',reason='noapay eligible bulk explicit protected reason')
   yield emit('no_reason','logging.getLogger(__name__).warning("composite_unsupported")','pass',reason='noapay eligible bulk explicit protected reason')
   yield emit('strict','if _p46_blocked_invoice(self, row)','if True','legacy')
   # Reorder the same constrained SQL before admission; remove only the ID exclusion.
   body=bulk(func,EXPIRE if entry=='expire' else PURGE,entry=='expire')
   line=next(l for l in body.splitlines(True) if 'conn.execute("UPDATE' in l or 'conn.execute("DELETE' in l)
   early=line.replace(' + " AND (id NOT IN (" + slots + "))"','').replace(', *protected','').replace('(cutoff)', '(cutoff,)')
   late=body.replace('        with self._get_conn() as conn:\n'+line,'').replace(PROTECTED,'        with self._get_conn() as conn:\n'+early+PROTECTED)
   name=entry+'_late';EXPECT[name]=[(case,'protected',BOUND)];yield name,change(ref,func,lambda s:late)
   if entry=='expire':
    yield emit('wrong_updated','(now, cutoff, *protected)','("2000-01-01T00:00:00", cutoff, *protected)','legacy')
    yield emit('wrong_status',"SET status='expired'","SET status='failed'",'legacy')
  else:
   gate='''        if invoice is not None and _p46_blocked_invoice(self, invoice):
            raise ValueError("composite_unsupported")
'''
   yield emit('omit_scope',gate,'')
   yield emit('reason','"composite_unsupported"','"unavailable"',reason='noapay selected cancel explicit refusal before DELETE')
   yield emit('strict','if invoice is not None and _p46_blocked_invoice(self, invoice):','if invoice is not None:','legacy')
   delete='''        with self._get_conn() as conn:
            conn.execute("DELETE FROM noapay_invoices WHERE id=?", (id_,))'''
   yield emit('late',gate+delete,delete+'\n'+gate)
   yield emit('wrong_selected_lookup','self.get_noapay_invoice(id_)','self.get_noapay_invoice(id_-1)')
   yield emit('wrong_selected_delete','(id_,))','(id_-1,))','legacy')
  for key,a,b,mode in [
   ('omit_order','            rows.append(order)','            rows.append(None)','protected'),
   ('wrong_ref','db.get_order(invoice["ref_id"])','db.get_order(invoice["id"])','protected'),
   ('wrong_namespace','            rows.append(order)','            rows.append(db.get_product(order["product_id"]))','protected'),
   ('wallet_strict','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "wallet_topup"):','wallet_collision')]:
   private=change(HELPER,'_p46_blocked_invoice',lambda s:once(s,a,b)).replace('_p46_blocked_invoice','_p46_mutant')
   text=private+change(ref,func,lambda s:once(s,'_p46_blocked_invoice(self, '+('invoice' if entry=='cancel' else 'row')+')','_p46_mutant(self, '+('invoice' if entry=='cancel' else 'row')+')'))
   name=entry+'_'+key;EXPECT[name]=[(case,mode,BOUND)];yield name,text

  # Real Noapay65minute created_at source and strict boundary; no expires_at column.
  for key,a,b,selected_case in [
   ('created_basis','created_at < ?','updated_at < ?','expire_new_equal'),
   ('equal','created_at < ?','created_at <= ?','expire_new_equal'),
   ('short_minutes','timedelta(minutes=65)','timedelta(minutes=60)','expire_new_equal'),
   ('long_minutes','timedelta(minutes=65)','timedelta(minutes=66)','expire_new_past')]:
   if entry=='expire':
    name=entry+'_'+key;EXPECT[name]=[(selected_case,'legacy',BOUND)];yield name,change(ref,func,lambda s,a=a,b=b:boundary(s,a,b))
  if entry=='purge':
   for key,a,b,selected_case in [
    ('created_basis','COALESCE(updated_at, created_at)','created_at','purge_new_updated'),
    ('equal','COALESCE(updated_at, created_at) < ?','COALESCE(updated_at, created_at) <= ?','purge_equal_updated')]:
    name=entry+'_'+key;EXPECT[name]=[(selected_case,'legacy',BOUND)];yield name,change(ref,func,lambda s,a=a,b=b:boundary(s,a,b))

  if entry=='expire':
   for key,a,b,selected_case in [
    ('omit_new',"('new','pending','opened')","('pending','opened')",'expire_new_past'),
    ('omit_pending',"('new','pending','opened')","('new','opened')",'expire_pending_past'),
    ('omit_opened',"('new','pending','opened')","('new','pending')",'expire_opened_past'),
    ('include_paid',"('new','pending','opened')","('new','pending','opened','paid')",'expire_paid_past'),
    ('include_confirmed',"('new','pending','opened')","('new','pending','opened','confirmed')",'expire_confirmed_past')]:
    name=entry+'_'+key;EXPECT[name]=[(selected_case,'legacy',BOUND)];yield name,change(ref,func,lambda s,a=a,b=b:boundary(s,a,b))
  if entry=='purge':
   for key,a,b,selected_case in [
    ('omit_rejected',"('completed','expired','rejected')","('completed','expired')",'purge_rejected_old'),
    ('include_cancelled',"('completed','expired','rejected')","('completed','expired','rejected','cancelled')",'purge_cancelled_old'),
    ('include_error',"('completed','expired','rejected')","('completed','expired','rejected','error')",'purge_error_old'),
    ('short_days','timedelta(days=days)','timedelta(days=days-1)','purge_equal_updated'),
    ('long_days','timedelta(days=days)','timedelta(days=days+1)','purge_completed_old')]:
    name=entry+'_'+key;EXPECT[name]=[(selected_case,'legacy',BOUND)];yield name,change(ref,func,lambda s,a=a,b=b:boundary(s,a,b))
