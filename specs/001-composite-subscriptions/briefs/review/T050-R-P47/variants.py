"""R70 caller-only references with accepted R69 SQL support retained independently."""
from pathlib import Path
import importlib.util
def load(label,path):
 spec=importlib.util.spec_from_file_location(label,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
HERE=Path(__file__).resolve().parent
p34=load('p34',HERE.parent/'T050-R-P34/variants.py')
p46=load('p46',HERE.parent/'T050-R-P46/variants.py')
HELPER=p34.HELPER.replace('_p34_blocked_invoice','_p47_blocked_invoice')
once=p34.once;change=p34.change
SOURCES=['handlers_admin.py','database.py'];EXPECT={}
REFUSE='noapay admin selected refusal before publication DELETE success or maintenance'
POSITIVE='noapay admin allowed view exact selected owner ref amount status keyboard before answer'
FLOW='noapay admin exact housekeeping deletion acknowledgment refresh order and eligible controls'
REASON='noapay admin explicit selected refusal without invoice secrets'
FILTER='''        excluded = [r["id"] for r in invoices if _p47_blocked_invoice(db, r)]
        if excluded:
            logging.getLogger(__name__).warning("composite_unsupported")
        invoices = [r for r in invoices if r["id"] not in excluded]
'''
READ='        invoices = (await asyncio.to_thread(db.get_noapay_invoices, 50))\n'
GUARD='''        if _p47_blocked_invoice(db, invoice):
            await call.answer("composite_unsupported", show_alert=True)
            return
'''
DELETE='            (await asyncio.to_thread(db.cancel_and_delete_noapay_invoice, invoice_id))'
ANSWER='            await call.answer("✅ فاکتور لغو و حذف شد.")'
EXPIRE='        (await asyncio.to_thread(db.expire_stale_noapay_invoices))'
PURGE='        (await asyncio.to_thread(db.purge_old_noapay_invoices, days=7))'
def variants(admin,database):
 dbref=next(p46.variants(database))[1]
 ref=HELPER+admin
 ref=change(ref,'cb_admin_noapay_payments',lambda s:once(s,READ,READ+FILTER))
 ref=change(ref,'cb_view_noapay_invoice',lambda s:once(s,'        status_text = {',GUARD+'        status_text = {'))
 cancel_guard='\n'.join('    '+l if l else l for l in GUARD.rstrip().split('\n'))+'\n'
 ref=change(ref,'cb_cancel_noapay_invoice',lambda s:once(once(s,DELETE,cancel_guard+DELETE),READ,READ+FILTER))
 yield 'reference',ref,dbref
 for entry,func,mode in [('list','cb_admin_noapay_payments','protected'),('view','cb_view_noapay_invoice','protected'),('cancel','cb_cancel_noapay_invoice','protected')]:
  def emit(key,fn,selected_mode=mode,reason=REFUSE,selected_entry=entry):
   name=entry+'_'+key;EXPECT[name]=[(selected_entry,selected_mode,reason)]
   return name,change(ref,func,fn),dbref
  if entry=='list':
   yield emit('omit_filter',lambda s:once(s,FILTER,''),reason=FLOW)
   yield emit('late_filter',lambda s:once(once(s,FILTER,''),'        await call.answer()\n','        await call.answer()\n'+FILTER),reason=FLOW)
   yield emit('reason',lambda s:once(s,'"composite_unsupported"','"unavailable"'),reason='noapay admin mixed exclusion explicit diagnostic at caller')
   yield emit('strict',lambda s:once(s,'if _p47_blocked_invoice(db, r)','if True'),selected_mode='legacy',reason=FLOW)
  else:
   gate=GUARD if entry=='view' else cancel_guard
   yield emit('omit_gate',lambda s:once(s,gate,''))
   yield emit('reason',lambda s:once(s,'call.answer("composite_unsupported", show_alert=True)','call.answer("unavailable", show_alert=True)'),reason=REASON)
   yield emit('strict',lambda s:once(s,'if _p47_blocked_invoice(db, invoice):','if True:'),selected_mode='pending' if entry=='view' else 'legacy',reason=POSITIVE if entry=='view' else FLOW)
   if entry=='view':
    yield emit('late_gate',lambda s:once(once(s,gate,''),'        await call.answer()\n','        await call.answer()\n'+gate))
   else:
    yield emit('late_gate',lambda s:once(s,gate+DELETE,DELETE+'\n'+gate.rstrip()))
  # Private caller resolver mutations preserve independent downstream SQL guards.
  for key,a,b,selected_mode in [('wrong_ref','db.get_order(invoice["ref_id"])','db.get_order(invoice["id"])','protected'),('omit_order','            rows.append(order)','            rows.append(None)','protected'),('wallet_strict','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "wallet_topup"):','wallet_collision')]:
   private=change(HELPER,'_p47_blocked_invoice',lambda s:once(s,a,b)).replace('_p47_blocked_invoice','_p47_mutant')
   altered=private+change(ref,func,lambda s:s.replace('_p47_blocked_invoice(db,','_p47_mutant(db,'))
   name=entry+'_'+key;EXPECT[name]=[(entry,selected_mode,FLOW if entry=='list' or selected_mode=='wallet_collision' and entry=='cancel' else POSITIVE if selected_mode=='wallet_collision' else REFUSE)];yield name,altered,dbref
  if entry=='view':
   for key,a,b in [('amount',"{invoice['amount_toman']:,}","{invoice['amount_toman']+1:,}"),('owner',"{invoice['user_id']}","{invoice['user_id']+1}"),('ref',"{invoice['ref_id']}","{invoice['ref_id']+1}"),('keyboard',"cancel_noapay_invoice:{invoice['id']}","cancel_noapay_invoice:{invoice['id']-1}"),('active','if invoice["status"] not in ("completed", "expired", "rejected"):','if True:')]:
    yield emit(key,lambda s,a=a,b=b:once(s,a,b),'completed' if key=='active' else 'pending',POSITIVE)
  if entry=='view':
   for key,a,b,selected_mode in [
    ('stars',"{invoice['stars_count']}","{invoice['stars_count']+1}",'pending'),
    ('quote',"{invoice['quoted_total_toman']:,}","{invoice['quoted_total_toman']+1:,}",'pending'),
    ('url','url=invoice["payment_url"]','url="https://wrong.example.invalid"','pending'),
    ('check_id',"check_noapay_invoice:{invoice['id']}","check_noapay_invoice:{invoice['id']-1}",'pending'),
    ('quote_omitted','        if invoice["quoted_total_toman"]:','        if False:','pending'),
    ('wrong_lookup','db.get_noapay_invoice, invoice_id','db.get_noapay_invoice, invoice_id-1','pending')]:
    yield emit(key,lambda s,a=a,b=b:once(s,a,b),selected_mode,POSITIVE)
   publish='        await replace_admin_view(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))'
   ack='        await call.answer()'
   yield emit('ack_before_view',lambda s:once(s,publish+'\n'+ack,ack+'\n'+publish),'pending',POSITIVE)
  if entry in ('list','cancel'):
   for key,a,b in [('no_expiry',EXPIRE,'        pass'),('no_purge',PURGE,'        pass'),('days',PURGE,PURGE.replace('days=7','days=6')),('limit',READ,READ.replace(', 50)',', 49)'))]:
    yield emit(key,lambda s,a=a,b=b:once(s,a,b),'protected' if entry=='list' else 'legacy',FLOW)
   def early_refresh(s):
    return once(once(s,READ+FILTER,''),EXPIRE,READ+FILTER+EXPIRE)
   yield emit('refresh_before_housekeeping',early_refresh,'protected' if entry=='list' else 'legacy',FLOW)
  if entry=='cancel':
   yield emit('answer_before_delete',lambda s:once(s,DELETE+'\n'+ANSWER,ANSWER+'\n'+DELETE),'legacy',FLOW)
   yield emit('wrong_delete',lambda s:once(s,DELETE,DELETE.replace('invoice_id))','invoice_id-1))')),'legacy',FLOW)
   yield emit('omit_refresh_filter',lambda s:once(s,FILTER,''),'legacy',FLOW)
   yield emit('wrong_lookup',lambda s:once(s,'db.get_noapay_invoice, invoice_id','db.get_noapay_invoice, invoice_id-1'),'protected',REFUSE)
