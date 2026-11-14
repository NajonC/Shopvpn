"""Independent upstream custom webhook reference, before logs/status/wrapper."""
import ast
SOURCES=['miniapp/server.py']
def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def change(s,name,fn):
    node=next(n for n in ast.parse(s).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    lines=s.splitlines(True);return ''.join(lines[:node.lineno-1])+fn(''.join(lines[node.lineno-1:node.end_lineno]))+''.join(lines[node.end_lineno:])
GUARD='''    if invoice["kind"] == "order":
        selected_order = db.get_order(invoice["ref_id"])
        selected_product = db.get_product(selected_order["product_id"]) if selected_order and selected_order["product_id"] else None
        for selected in (selected_order, selected_product):
            if selected and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
                raise HTTPException(403, "composite_unsupported")
'''
def variants(web):
    entry='api_custom_gateway_webhook';log='    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))'
    helper='    await _complete_custom_gateway_payment(db, tenant, invoice)'
    ref=change(web,entry,lambda s:once(s,log,GUARD+'\n'+log));yield 'reference',ref
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected is not None'),('kind_scope','if invoice["kind"] == "order":','if True:'),('auth_bypass','if not gw.check_webhook_auth(headers, query, raw_body):','if False:'),('skip_log',log,'    pass'),('wrong_log_status','status=str(parsed.get("success"))','status="wrong"'),('wrong_txn','txn_id=ref_val, verified=True,\n                          status=str','txn_id="wrong", verified=True,\n                          status=str'),('wrong_verified','txn_id=ref_val, verified=True,\n                          status=str','txn_id=ref_val, verified=False,\n                          status=str'),('skip_helper',helper,'    pass'),('failed_branch','if parsed.get("success") is False:','if False:'),('unmapped_branch','if parsed.get("success") is None:','if False:'),('amount_bypass','if not _gateway_amount_ok(config, invoice, parsed.get("amount")):','if False:'),('failed_status','db.update_custom_gateway_invoice_status(invoice["id"], "failed")','db.update_custom_gateway_invoice_status(invoice["id"], "pending")'),('unmapped_status','db.update_custom_gateway_invoice_status(invoice["id"], "pending")','db.update_custom_gateway_invoice_status(invoice["id"], "failed")'),('skip_ref_lookup','invoice = db.get_custom_gateway_invoice_by_gateway_ref(row["id"], ref_val)','invoice = None'),('skip_query_lookup','invoice = db.get_custom_gateway_invoice_by_txn(row["id"], query.get("txn"))','invoice = None')]:
        # failed-status write occurs twice (negative response and amount mismatch).
        if name=='failed_status':
            def replace_two(s):
                assert s.count(b)==2,(name,s.count(b))
                return s.replace(b,a)
            yield name,change(ref,entry,replace_two);continue
        yield name,change(ref,entry,lambda s:once(s,b,a))
    yield 'late_guard',change(ref,entry,lambda s:once(once(s,GUARD,''),helper,GUARD+helper))
    yield 'helper_before_log',change(ref,entry,lambda s:once(once(s,helper,''),log,helper+'\n'+log))
    yield 'swallow_helper',change(ref,entry,lambda s:once(s,helper,'    try:\n    '+helper+'\n    except RuntimeError:\n        pass'))
    yield 'boundary_overstrict',change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)','return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], 0)'))
    for name,b,a in [('wrapper_repeat','if invoice["status"] == "completed":','if False:'),('wrapper_skip_status','    db.update_custom_gateway_invoice_status(invoice["id"], "completed")','    pass')]:
        yield name,change(ref,'_complete_custom_gateway_payment',lambda s:once(s,b,a))

    yield 'amount_missing_overstrict',change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)','return paid_amount is not None and payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)'))
    yield 'amount_loose',change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)','return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], 2)'))
    yield 'swallow_log',change(ref,entry,lambda s:once(s,log,'    try:\n    '+log.replace('\n','\n    ')+'\n    except RuntimeError:\n        return {"status": "ok"}'))
    line='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")'
    yield 'swallow_status',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        return'))
