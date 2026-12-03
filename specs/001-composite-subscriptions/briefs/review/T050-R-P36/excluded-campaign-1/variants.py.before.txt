"""R57/R58 source-derived registered caller reference; independent selector/order mutations."""
from pathlib import Path
import importlib.util,ast
SOURCES=['handlers_admin.py','abangateway_payment.py','blupal_payment.py','noapay_payment.py'];EXPECT={}
p=Path(__file__).resolve().parent.parent/'T050-R-P34/variants.py';spec=importlib.util.spec_from_file_location('p34',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
HELPER=m.HELPER.replace('_p34_blocked_invoice','_p36_blocked_invoice');once=m.once;change=m.change
ACK='        await call.answer("در حال بررسی...")'
GUARD='''        if await asyncio.to_thread(_p36_blocked_invoice, db, invoice):
            await call.answer("composite_unsupported", show_alert=True)
            return
'''
BOUND='selected admin provider admission before progress verifier status and fulfillment'
POS='selected admin provider '
def user_variants(source):
 ref=HELPER+source
 for provider in ('abangateway','blupal','noapay'):ref=change(ref,'cb_check_'+provider+'_invoice',lambda s:once(s,ACK,GUARD+ACK))
 yield 'reference',ref
 for provider in ('abangateway','blupal','noapay'):
  func='cb_check_'+provider+'_invoice'
  def emit(key,a,b,mode,reason=BOUND,where=func):
   text=change(ref,where,lambda s:once(s,a,b));assert text!=ref;ast.parse(text);name=provider+'_'+key;EXPECT[name]=[(provider,mode,reason)];return name,text
  yield emit('omit_binding',GUARD,'','custom_target')
  yield emit('late',GUARD+ACK,ACK+'\n'+GUARD,'custom_target')
  yield emit('late_verify',GUARD+ACK,f'        result = await {provider}_payment.try_verify_and_finalize(db, invoice)\n'+GUARD+ACK,'custom_target')
  yield emit('reason','"composite_unsupported"','"unavailable"','custom_target','explicit selected admin provider refusal')
  yield emit('alert','"composite_unsupported", show_alert=True','"composite_unsupported", show_alert=False','custom_target','explicit selected admin provider refusal')
  yield emit('strict','if await asyncio.to_thread(_p36_blocked_invoice, db, invoice):','if True:','custom_legacy',POS+'exact invoice id kind ref owner amount status siblings')
  for key,a,b,mode in [
   ('stock_order','            rows.append(order)','            rows.append(None)','stock_order'),
   ('custom_target','                rows.append(target)\n','                rows.append(None)\n','custom_target'),
   ('custom_product','rows.append(db.get_custom_config_product(target["product_id"]))','rows.append(None)','custom_product'),
   ('custom_purchase','rows.append(db.get_custom_config_product(order["custom_product_id"]))','rows.append(None)','custom_purchase'),
   ('pool_target','                    rows.append(target)\n','                    rows.append(None)\n','pool_target'),
   ('pool_product','rows.append(db.get_product(target["product_id"]))','rows.append(None)','pool_product'),
   ('request_target','            rows.append(request)','            rows.append(None)','request_target'),
   ('request_product','rows.append(db.get_product(request["supply_product_id"]))','rows.append(None)','request_product'),
   ('stock_namespace','db.get_product(order["product_id"])','db.get_custom_config_product(order["product_id"])','custom_target'),
   ('custom_namespace','db.get_custom_config_product(target["product_id"])','db.get_product(target["product_id"])','custom_product'),
   ('pool_namespace','db.get_product(target["product_id"])','db.get_custom_config_product(target["product_id"])','pool_product'),
   ('custom_target_namespace','db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])','db.get_config_by_id(order["renewal_target_id"])','custom_target'),
   ('pool_target_namespace','db.get_config_by_id(order["renewal_target_id"])','(lambda t: dict(t, assigned_user_id=t["user_id"]) if t is not None else None)(db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"]))','pool_target'),
   ('request_namespace','request = db.get_reseller_request(invoice["ref_id"])','request = (lambda r: dict(r, supply_model="fixed_product", supply_product_id=r["product_id"]) if r is not None else None)(db.get_order(invoice["ref_id"]))','request_product'),
   ('ref_invoice_id','invoice["ref_id"]','invoice["id"]','custom_target')]:
   if key=='custom_purchase' and provider!='noapay':continue
   if key in ('stock_order','stock_product','stock_namespace') or (key in ('pool_product','pool_namespace') and provider!='noapay'):continue
   if key=='custom_target':a='                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])\n'+a;b='                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])\n'+b
   # Shared resolver faults scoped to one binding, retaining the full helper for all other callers.
   helper=change(HELPER,'_p36_blocked_invoice',lambda s,a=a,b=b:s.replace(a,b) if key=='ref_invoice_id' else once(s,a,b))
   private=helper.replace('_p36_blocked_invoice','_p36_mutant')
   text=private+change(ref,func,lambda s:once(s,'_p36_blocked_invoice, db, invoice','_p36_mutant, db, invoice'))
   name=provider+'_'+key;EXPECT[name]=[(provider,mode,BOUND)];
   if key=='custom_namespace':EXPECT[name].append((provider,'custom_collision',POS+'publication order'))
   if key=='pool_namespace':EXPECT[name].append((provider,'pool_collision',POS+'publication order'))
   yield name,text
  for key,a,b,mode in [
   ('request_kind_as_order','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "reseller_request"):', 'request_product'),
   ('wallet_strict','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "wallet_topup"):','wallet_collision'),
   ('request_collision','elif invoice["kind"] == "reseller_request":','elif invoice["kind"] == "reseller_request":\n        if composite(db.get_order(invoice["ref_id"])): return True','request_collision'),
   ('nonfixed_strict',' and request["supply_model"] == "fixed_product"','','nonfixed')]:
   helper=change(HELPER,'_p36_blocked_invoice',lambda s,a=a,b=b:once(s,a,b)).replace('_p36_blocked_invoice','_p36_mutant')
   text=helper+change(ref,func,lambda s:once(s,'_p36_blocked_invoice, db, invoice','_p36_mutant, db, invoice'));name=provider+'_'+key;EXPECT[name]=[(provider,mode,BOUND if key=='request_kind_as_order' else POS+('exact invoice id kind ref owner amount status siblings' if key=='wallet_strict' else 'publication order'))];yield name,text
  yield emit('wrong_invoice',f'db.get_{provider}_invoice, invoice_id',f'db.get_{provider}_invoice, invoice_id-1','custom_target')
  yield emit('wrong_verifier_input',f'try_verify_and_finalize(db, invoice)',f'try_verify_and_finalize(db, db.get_{provider}_invoice(invoice_id-1))','custom_legacy',POS+'exact invoice id kind ref owner amount status siblings')
  yield emit('wrong_order_ref','db, bot, invoice["ref_id"]','db, bot, invoice["ref_id"]+1','custom_legacy',POS+'exact finalizer reference')
  yield emit('wrong_topup_ref','finalize_paid_topup(db, invoice["ref_id"])','finalize_paid_topup(db, invoice["ref_id"]+1)','wallet_collision',POS+'exact finalizer reference')
  yield emit('kind_dispatch','if invoice["kind"] == "wallet_topup":','if False:','wallet_collision',POS+'publication order')
  yield emit('wrong_bot','db, bot, invoice["ref_id"]','db, None, invoice["ref_id"]','custom_legacy',POS+'bot notifier binding')
  yield emit('wrong_result','await call.message.answer(text)','await call.message.answer("wrong")','custom_legacy',POS+'exact result recipient')
  yield emit('wrong_recipient','await call.message.answer(text)','call.message.chat = type(call.message.chat)(call.message.chat.id+1)\n            await call.message.answer(text)','custom_legacy',POS+'exact result recipient')
  text=change(ref,func,lambda s:once(once(s,'        if result == "verified_now":','        if result == "verified_now":\n            await call.message.answer("✅ این سفارش قبلاً بررسی و تحویل داده شده است.")'),'            await call.message.answer(text)','            pass'));name=provider+'_publish_before_finalizer';EXPECT[name]=[(provider,'custom_legacy',POS+'publication order')];yield name,text
  verify=f'        result = await {provider}_payment.try_verify_and_finalize(db, invoice)'
  yield emit('verify_before_progress',ACK+'\n'+verify,verify+'\n'+ACK,'custom_legacy',POS+'publication order')
  yield emit('invoice_amount',ACK,ACK+f'\n        with db._get_conn() as conn: conn.execute("UPDATE {provider}_invoices SET amount_toman=999 WHERE id=?", (invoice_id,))','custom_legacy',POS+'exact invoice id kind ref owner amount status siblings')


def variants(source,*payments):
 assert len(payments)==3
 guarded=[]
 for provider,text in zip(('abangateway','blupal','noapay'),payments):
  anchor='    invoice_token = invoice_row["invoice_token"]' if provider=='noapay' else '    invoice_id = invoice_row["invoice_id"]'
  guard='    from handlers_admin import _p36_blocked_invoice\n    if _p36_blocked_invoice(db, invoice_row):\n        return "error:composite_unsupported"\n'
  guarded.append(change(text,'try_verify_and_finalize',lambda s,anchor=anchor:once(s,anchor,guard+anchor)))
 for name,text in user_variants(source):yield name,text,*guarded
