"""R62 scratch-only typed admission; retain independent downstream guard."""
from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parent.parent/'T050-R-P34/variants.py'
spec=importlib.util.spec_from_file_location('p34',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
HELPER=m.HELPER.replace('_p34_blocked_invoice','_p39_blocked_invoice');once=m.once;change=m.change
SOURCES=['miniapp/server.py'];EXPECT={}
BOUND='selected custom admission before verification log status result completion'
GUARD='''    if _p39_blocked_invoice(db, invoice):
        raise HTTPException(403, "composite_unsupported")
'''
LOG='''    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,
                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))'''
def variants(source):
 ref=HELPER+source
 for func,anchor in [('api_custom_gateway_webhook',LOG),('api_custom_gateway_return','    gw = payment_engine.GenericGateway(config)'),('_complete_custom_gateway_payment','    if invoice["status"] == "completed":')]:
  ref=change(ref,func,lambda s:once(s,anchor,GUARD+anchor))
 yield 'reference',ref
 for entry,func,paths in [('webhook','api_custom_gateway_webhook',('txn','gateway_ref','query_txn')),('return','api_custom_gateway_return',('verify','no_verify'))]:
  def emit(key,a,b,mode,reason=BOUND,selected_paths=paths):
   text=change(ref,func,lambda s:once(s,a,b));name=entry+'_'+key;EXPECT[name]=[(p,mode,reason) for p in selected_paths];return name,text
  yield emit('omit_binding',GUARD,'','custom_target')
  yield emit('reason','"composite_unsupported"','"unavailable"','custom_target','selected custom explicit refusal')
  yield emit('strict','if _p39_blocked_invoice(db, invoice):','if True:','custom_legacy','selected custom exact permitted response HTML')
  anchor=LOG if entry=='webhook' else '    return HTMLResponse(\n'
  text=change(ref,func,lambda s:once(once(s,GUARD,''),anchor,anchor+'\n'+GUARD if entry=='webhook' else GUARD+anchor))
  name=entry+'_late';EXPECT[name]=[(p,'custom_target',BOUND) for p in paths];yield name,text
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
   ('request_as_order','if invoice["kind"] == "order":','if invoice["kind"] in ("order", "reseller_request"):','request_product'),
   ('request_collision','elif invoice["kind"] == "reseller_request":','elif invoice["kind"] == "reseller_request":\n        if composite(db.get_order(invoice["ref_id"])): return True','request_collision'),
   ('nonfixed_strict',' and request["supply_model"] == "fixed_product"','','nonfixed')]:
   private=change(HELPER,'_p39_blocked_invoice',lambda s:once(s,a,b)).replace('_p39_blocked_invoice','_p39_mutant')
   text=private+change(ref,func,lambda s:once(s,'_p39_blocked_invoice(db, invoice)','_p39_mutant(db, invoice)'));name=entry+'_'+key
   reason=BOUND if mode in ('custom_purchase','custom_target','custom_product','pool_target','pool_product','request_target','request_product') else 'selected custom exact permitted response HTML'
   EXPECT[name]=[(p,mode,reason) for p in paths]
   if key in ('custom_namespace','pool_namespace'):EXPECT[name]+=[(p,'custom_collision' if key=='custom_namespace' else 'pool_collision','selected custom exact permitted response HTML') for p in paths]
   yield name,text
  yield emit('wrong_gateway','row["id"],','row["id"]-1,','custom_legacy','selected custom configured gateway exact invoice lookup arguments') if entry=='return' else emit('wrong_gateway','db.get_custom_gateway_invoice_by_txn(row["id"], ref_val)','db.get_custom_gateway_invoice_by_txn(row["id"]-1, ref_val)','custom_legacy','selected custom configured gateway exact invoice lookup arguments',('txn',))
  if entry=='webhook':
   yield emit('wrong_ref_gateway','db.get_custom_gateway_invoice_by_gateway_ref(row["id"], ref_val)','db.get_custom_gateway_invoice_by_gateway_ref(row["id"]-1, ref_val)','custom_legacy','selected custom configured gateway exact invoice lookup arguments',('gateway_ref',))
   yield emit('wrong_query_gateway','db.get_custom_gateway_invoice_by_txn(row["id"], query.get("txn"))','db.get_custom_gateway_invoice_by_txn(row["id"]-1, query.get("txn"))','custom_legacy','selected custom configured gateway exact invoice lookup arguments',('query_txn',))
   yield emit('wrong_log','status=str(parsed.get("success"))','status="wrong"','custom_legacy','selected custom exact verified log arguments')
   yield emit('wrong_txn','txn_id=ref_val, verified=True,\n                          status=str','txn_id="wrong", verified=True,\n                          status=str','custom_legacy','selected custom exact verified log arguments')
  else:
   for key,a,b in [('amount','amount=verify_amount,','amount=1,'),('toman','amount_toman=invoice["amount_toman"],','amount_toman=1,'),('order','order_id=invoice["txn_id"]','order_id="wrong"'),('ref','gateway_ref=invoice["gateway_ref"] or ""','gateway_ref="wrong"'),('query','query=query, tenant_id','query={}, tenant_id'),('tenant','tenant_id=tenant.tenant_id or "main"','tenant_id="wrong"')]:
    yield emit('wrong_'+key,a,b,'custom_legacy','selected custom exact verify amount order reference query tenant',('verify',))
   yield emit('failed_status','db.update_custom_gateway_invoice_status(invoice["id"], "failed")','db.update_custom_gateway_invoice_status(invoice["id"], "pending")','custom_legacy','selected custom exact invoice status owner amount siblings',('no_verify',))
   yield emit('false_html','    success_text = "پرداخت شما تایید شد ✅"','    success_text = "wrong"','custom_legacy','selected custom exact permitted response HTML',('verify',))
  yield emit('wrong_handoff','_complete_custom_gateway_payment(db, tenant, invoice)','_complete_custom_gateway_payment(db, tenant, db.get_custom_gateway_invoice(invoice["id"]-1))','custom_legacy','selected custom exact invoice status owner amount siblings',('txn',) if entry=='webhook' else ('verify',))
