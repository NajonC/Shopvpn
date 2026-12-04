"""R59/R60 source-derived signed route reference, guards retained downstream."""
from pathlib import Path
import ast,importlib.util
p=Path(__file__).resolve().parent.parent/'T050-R-P34/variants.py';spec=importlib.util.spec_from_file_location('p34',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
HELPER=m.HELPER.replace('_p34_blocked_invoice','_p37_blocked_invoice');once=m.once;change=m.change
SOURCES=['miniapp/server.py','noapay_payment.py'];EXPECT={}
BOUND='selected signed webhook admission before metadata verify status log handoff'
POS='selected signed webhook '
GUARD='''    if _p37_blocked_invoice(db, invoice):
        raise HTTPException(status_code=403, detail="composite_unsupported")
'''
IPN='''        if _p37_blocked_invoice(db, invoice):
            raise HTTPException(status_code=403, detail="composite_unsupported")
'''
def variants(source,payment):
 ref=HELPER+change(source,'api_nowpayments_ipn',lambda s:once(s,'        await asyncio.to_thread(\n            db.merge_extra_invoice_meta',IPN+'        await asyncio.to_thread(\n            db.merge_extra_invoice_meta'))
 ref=change(ref,'api_noapay_webhook',lambda s:once(s,'    result = await noapay_payment.try_verify_and_finalize(db, invoice)',GUARD+'    result = await noapay_payment.try_verify_and_finalize(db, invoice)'))
 anchor='    invoice_token = invoice_row["invoice_token"]';down='    from miniapp.server import _p37_blocked_invoice\n    if _p37_blocked_invoice(db, invoice_row):\n        return "error:composite_unsupported"\n'
 guarded=change(payment,'try_verify_and_finalize',lambda s:once(s,anchor,down+anchor))
 yield 'reference',ref,guarded
 for entry,func,guard in [('ipn','api_nowpayments_ipn',IPN),('noapay','api_noapay_webhook',GUARD)]:
  def emit(key,a,b,mode,reason=BOUND):
   text=change(ref,func,lambda s:once(s,a,b));name=entry+'_'+key;EXPECT[name]=[(entry,mode,reason)];yield name,text,guarded
  yield from emit('omit_binding',guard,'','custom_target')
  yield from emit('reason','detail="composite_unsupported"','detail="unavailable"','custom_target','explicit selected signed webhook refusal')
  yield from emit('strict','if _p37_blocked_invoice(db, invoice):','if True:','custom_legacy',POS+'exact allowed response')
  if entry=='ipn':
   merge='''        await asyncio.to_thread(
            db.merge_extra_invoice_meta, invoice["id"],
            {"payment_id": str(payment_id), "payment_status": str(body.get("payment_status") or "")},
        )'''
   yield from emit('late',guard+merge,merge+'\n'+guard,'custom_target')
   yield from emit('wrong_tenant','db.merge_extra_invoice_meta, invoice["id"]','main_db.merge_extra_invoice_meta, main_db.get_extra_invoice_by_order_number(order_number)["id"]','custom_legacy','selected webhook exact tenant preserved')
   yield from emit('wrong_id','db.merge_extra_invoice_meta, invoice["id"]','db.merge_extra_invoice_meta, invoice["id"]-1','custom_legacy',POS+'exact invoice metadata status amount owner siblings')
   yield from emit('wrong_payment_id','str(payment_id), "payment_status"','str(payment_id)+"x", "payment_status"','custom_legacy',POS+'exact invoice metadata status amount owner siblings')
   yield from emit('wrong_payment_status','str(body.get("payment_status") or "")','"wrong"','custom_legacy',POS+'exact invoice metadata status amount owner siblings')
   # SQL mutation keeps method/interface valid while discarding unrelated metadata.
   text=change(ref,func,lambda s:once(s,merge,merge+'\n        with db._get_conn() as conn:\n            conn.execute("UPDATE extra_gateway_invoices SET meta=? WHERE id=?", (json.dumps({"payment_id": str(payment_id), "payment_status": str(body.get("payment_status") or "")}), invoice["id"]))'))
   name=entry+'_lost_metadata';EXPECT[name]=[(entry,'custom_legacy',POS+'exact invoice metadata status amount owner siblings')];yield name,text,guarded
  else:
   verify='    result = await noapay_payment.try_verify_and_finalize(db, invoice)'
   yield from emit('late_verify',guard+verify,verify+'\n'+guard,'custom_target')
   yield from emit('wrong_verify','try_verify_and_finalize(db, invoice)','try_verify_and_finalize(db, db.get_noapay_invoice(invoice["id"]-1))','custom_legacy',POS+'exact invoice metadata status amount owner siblings')
   refresh='    invoice = db.get_noapay_invoice_by_token(invoice_token)\n    await _complete_generic_gateway_payment'
   yield from emit('drop_refetch',refresh,'    await _complete_generic_gateway_payment','custom_legacy','selected Noapay verify status log refetch handoff order')
   yield from emit('wrong_handoff','await _complete_generic_gateway_payment(db, tenant, invoice)','await _complete_generic_gateway_payment(db, tenant, db.get_noapay_invoice(invoice["id"]-1))','custom_legacy','selected Noapay exact tenant invoice recipient handoff')
   yield from emit('wrong_result','return {"status": "ok"}','return {"status": "wrong"}','custom_legacy',POS+'exact allowed response')
   log='''    db.log_webhook_event(gateway="noapay", txn_id=invoice_token, verified=(result == "verified_now"),
                          status=result, raw_body=raw_body.decode("utf-8", "ignore"))'''
   early=log.replace('(result == "verified_now")','True').replace('status=result','status="verified_now"')
   text=change(ref,func,lambda s:once(once(s,log,''),verify,early+'\n'+verify));name=entry+'_advance_log';EXPECT[name]=[(entry,'custom_legacy','selected Noapay verify status log refetch handoff order')];yield name,text,guarded
   yield from emit('wrong_txn','gateway="noapay", txn_id=invoice_token, verified=(result','gateway="noapay", txn_id="wrong", verified=(result','custom_legacy','selected Noapay exact verified log after completion')
  for key,a,b,mode in [
   ('custom_purchase','rows.append(db.get_custom_config_product(order["custom_product_id"]))','rows.append(None)','custom_purchase'),
   ('custom_target','                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])\n                rows.append(target)','                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])\n                rows.append(None)','custom_target'),
   ('custom_product','rows.append(db.get_custom_config_product(target["product_id"]))','rows.append(None)','custom_product'),
   ('pool_target','                    rows.append(target)','                    rows.append(None)','pool_target'),
   ('pool_product','rows.append(db.get_product(target["product_id"]))','rows.append(None)','pool_product'),
   ('request_target','            rows.append(request)','            rows.append(None)','request_target'),
   ('request_product','rows.append(db.get_product(request["supply_product_id"]))','rows.append(None)','request_product'),
   ('custom_namespace','db.get_custom_config_product(target["product_id"])','db.get_product(target["product_id"])','custom_product'),
   ('pool_namespace','db.get_product(target["product_id"])','db.get_custom_config_product(target["product_id"])','pool_product'),
   ('custom_target_namespace','db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])','db.get_config_by_id(order["renewal_target_id"])','custom_target'),
   ('pool_target_namespace','db.get_config_by_id(order["renewal_target_id"])','(lambda t: dict(t, assigned_user_id=t["user_id"]) if t is not None else None)(db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"]))','pool_target'),
   ('request_namespace','request = db.get_reseller_request(invoice["ref_id"])','request = (lambda r: dict(r, supply_model="fixed_product", supply_product_id=r["product_id"]) if r is not None else None)(db.get_order(invoice["ref_id"]))','request_product'),
   ('wallet_strict','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "wallet_topup"):','wallet_collision'),
   ('request_kind_as_order','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "reseller_request"):','request_product'),
   ('request_collision','elif invoice["kind"] == "reseller_request":','elif invoice["kind"] == "reseller_request":\n        if composite(db.get_order(invoice["ref_id"])): return True','request_collision'),
   ('nonfixed_strict',' and request["supply_model"] == "fixed_product"','','nonfixed')]:
   private=change(HELPER,'_p37_blocked_invoice',lambda s:once(s,a,b)).replace('_p37_blocked_invoice','_p37_mutant')
   text=private+change(ref,func,lambda s:once(s,'_p37_blocked_invoice(db, invoice)','_p37_mutant(db, invoice)'));name=entry+'_'+key;EXPECT[name]=[(entry,mode,BOUND if mode in ('custom_purchase','custom_target','custom_product','pool_target','pool_product','request_target','request_product') else POS+'exact allowed response')]
   if key=='custom_namespace':EXPECT[name].append((entry,'custom_collision',POS+'exact allowed response'))
   if key=='pool_namespace':EXPECT[name].append((entry,'pool_collision',POS+'exact allowed response'))
   yield name,text,guarded
