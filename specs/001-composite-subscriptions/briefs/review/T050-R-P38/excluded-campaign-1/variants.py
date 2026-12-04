"""R61 actual signed status pre-auth and matched SMS first-effect references."""
from pathlib import Path
import ast,importlib.util
p=Path(__file__).resolve().parent.parent/'T050-R-P34/variants.py';spec=importlib.util.spec_from_file_location('p34',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
HELPER=m.HELPER.replace('_p34_blocked_invoice','_p38_blocked_invoice');once=m.once;change=m.change
SOURCES=['miniapp/server.py','card_to_card_payment.py'];EXPECT={}
BOUND='selected card admission before auth sequence expiry match status log publication'
AUTH='''    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_card_auto_invoice_status":
        try:
            selected_id = int(request.path_params.get("invoice_id"))
        except (TypeError, ValueError):
            selected_id = None
        selected_invoice = tenant.db.get_card_to_card_invoice(selected_id) if selected_id is not None else None
        if selected_invoice is not None and selected_invoice["user_id"] == tg_user["id"] and _p38_blocked_invoice(tenant.db, selected_invoice):
            raise HTTPException(status_code=403, detail="Composite Mini App retrieval is unsupported")
'''
SMS='''    candidate = db.get_pending_card_to_card_invoice_by_amount(amount_toman)
    if candidate is not None and _p38_blocked_invoice(db, candidate):
        raise HTTPException(status_code=403, detail="composite_unsupported")
'''
def variants(source,payment):
 ref=HELPER+change(source,'get_verified_user',lambda s:once(once(s,'def get_verified_user(x_init_data','def get_verified_user(request: Request, x_init_data'),'    tg_user = result["user"]','    tg_user = result["user"]\n'+AUTH))
 anchor='    invoice = card_to_card_payment.match_and_complete('
 ref=change(ref,'api_sms_forwarder_webhook',lambda s:once(s,anchor,SMS+anchor))
 downstream='''    from miniapp.server import _p38_blocked_invoice
    selected = db.get_pending_card_to_card_invoice_by_amount(amount_toman)
    if selected is not None and _p38_blocked_invoice(db, selected):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="composite_unsupported")
'''
 guarded=change(payment,'match_and_complete',lambda s:once(s,'    db.expire_stale_card_to_card_invoices()',downstream+'    db.expire_stale_card_to_card_invoices()'))
 yield 'reference',ref,guarded
 for entry,func,guard in [('sms','api_sms_forwarder_webhook',SMS),('status','get_verified_user',AUTH)]:
  def emit(key,a,b,mode,reason=BOUND):
   text=change(ref,func,lambda s:once(s,a,b));name=entry+'_'+key;EXPECT[name]=[(entry,mode,reason)];yield name,text,guarded
  yield from emit('omit_binding',guard,'','custom_target')
  reason='composite_unsupported' if entry=='sms' else 'Composite Mini App retrieval is unsupported'
  yield from emit('reason','detail="'+reason+'"','detail="unavailable"','custom_target','explicit selected card refusal after valid authentication ownership')
  condition='if candidate is not None and _p38_blocked_invoice(db, candidate):' if entry=='sms' else 'if selected_invoice is not None and selected_invoice["user_id"] == tg_user["id"] and _p38_blocked_invoice(tenant.db, selected_invoice):'
  yield from emit('strict',condition,'if True:','custom_legacy','selected card exact permitted response')
  if entry=='status':
   # Valid signature/owned selection, same403 after actual upsert, including users sequence.
   text=change(ref,func,lambda s:once(once(s,AUTH,''),'    return tg_user["id"], tenant.db, tenant',AUTH+'    return tg_user["id"], tenant.db, tenant'))
   name='status_after_auth_upsert';EXPECT[name]=[(entry,'custom_target',BOUND)];yield name,text,guarded
   yield from emit('owner_bypass','selected_invoice["user_id"] == tg_user["id"]','True','foreign_owner','selected signed status invalid signature foreign owner opaque')
   yield from emit('wrong_auth_owner','tenant.db.add_or_update_user(tg_user["id"]','tenant.db.add_or_update_user(tg_user["id"]+1','custom_legacy','selected signed status exact auth user tenant expiry arguments')
   statusfunc='api_card_auto_invoice_status'
   def emitstatus(key,a,b,mode,reason):
    text=change(ref,statusfunc,lambda s:once(s,a,b));name='status_'+key;EXPECT[name]=[('status',mode,reason)];yield name,text,guarded
   yield from emitstatus('no_expiry','    db.expire_stale_card_to_card_invoices()','    pass','custom_purchase_legacy','selected signed status exact invoice expiry amount owner siblings')
   refresh='    invoice = db.get_card_to_card_invoice(invoice_id)\n    return'
   yield from emitstatus('drop_reread',refresh,'    return','custom_purchase_legacy','selected signed status exact status amount publication')
   yield from emitstatus('wrong_reread',refresh,'    invoice = db.get_card_to_card_invoice(invoice_id-1)\n    return','custom_legacy','selected signed status exact status amount publication')
   yield from emitstatus('wrong_amount','"amount_toman": invoice["amount_toman"]','"amount_toman": invoice["amount_toman"]+1','custom_legacy','selected signed status exact status amount publication')
   yield from emitstatus('wrong_status','"status": invoice["status"]','"status": "wrong"','custom_legacy','selected signed status exact status amount publication')
   # Remove pre-auth gate and relocate same rule after real stale expiry.
   text=change(ref,'get_verified_user',lambda s:once(s,AUTH,''));text=change(text,statusfunc,lambda s:once(s,'    db.expire_stale_card_to_card_invoices()','    db.expire_stale_card_to_card_invoices()\n    if _p38_blocked_invoice(db, invoice):\n        raise HTTPException(403, "Composite Mini App retrieval is unsupported")'));name='status_after_expiry';EXPECT[name]=[(entry,'custom_target',BOUND)];yield name,text,guarded
  else:
   match='''    invoice = card_to_card_payment.match_and_complete(
        db, amount_toman, sender=body.get("sender"), body=body.get("body"),
        device_id=body.get("device_id"),
    )'''
   yield from emit('late_match',SMS+match,match+'\n'+SMS,'custom_target')
   yield from emit('wrong_amount','match_and_complete(\n        db, amount_toman','match_and_complete(\n        db, amount_toman+1','custom_legacy','selected SMS exact matched invoice state metadata amount owner siblings')
   yield from emit('wrong_metadata','sender=body.get("sender"), body=body.get("body")','sender="wrong", body=body.get("body")','custom_legacy','selected SMS exact matched invoice state metadata amount owner siblings')
   yield from emit('wrong_txn','txn_id=str(invoice["id"])','txn_id="wrong"','custom_legacy','selected SMS exact matched log after persisted completion')
   yield from emit('wrong_handoff','_complete_generic_gateway_payment(db, tenant, invoice)','_complete_generic_gateway_payment(db, tenant, db.get_card_to_card_invoice(invoice["id"]-1))','custom_legacy','selected SMS exact selected invoice owner recipient tenant handoff')
   yield from emit('wrong_tenant','        db, amount_toman, sender','        main_db, amount_toman, sender','custom_legacy','selected card exact actual tenant preserved')
   log='''    db.log_webhook_event(gateway="card_to_card_sms", txn_id=str(invoice["id"]), verified=True,
                          status="matched", raw_body=json.dumps(body, ensure_ascii=False))'''
   early=log.replace('str(invoice["id"])','str(candidate["id"])');text=change(ref,func,lambda s:once(once(s,log,''),match,early+'\n'+match));name='sms_advance_log';EXPECT[name]=[(entry,'custom_legacy','selected SMS match expiry completion log handoff order')];yield name,text,guarded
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
   private=change(HELPER,'_p38_blocked_invoice',lambda s:once(s,a,b)).replace('_p38_blocked_invoice','_p38_mutant')
   call='_p38_blocked_invoice(db, candidate)' if entry=='sms' else '_p38_blocked_invoice(tenant.db, selected_invoice)'
   text=private+change(ref,func,lambda s:once(s,call,call.replace('_p38_blocked_invoice','_p38_mutant')));name=entry+'_'+key;EXPECT[name]=[(entry,mode,BOUND if mode in ('custom_purchase','custom_target','custom_product','pool_target','pool_product','request_target','request_product') else 'selected card exact permitted response')]
   if key=='custom_namespace':EXPECT[name].append((entry,'custom_collision','selected card exact permitted response'))
   if key=='pool_namespace':EXPECT[name].append((entry,'pool_collision','selected card exact permitted response'))
   yield name,text,guarded
