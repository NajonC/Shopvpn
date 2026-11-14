"""Terminal webhook rule mutations; independent fresh reference per edit."""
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
def original_variants(web):
    entry='api_custom_gateway_webhook';log='    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))'
    helper='    await _complete_custom_gateway_payment(db, tenant, invoice)'
    ref=change(web,entry,lambda s:once(s,log,GUARD+'\n'+log));yield 'reference',ref
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected is not None'),('skip_log',log,'    pass'),('log_status','status=str(parsed.get("success"))','status="wrong"'),('log_ref','txn_id=ref_val, verified=True,\n                          status=str','txn_id="wrong", verified=True,\n                          status=str'),('log_verified','txn_id=ref_val, verified=True,\n                          status=str','txn_id=ref_val, verified=False,\n                          status=str'),('skip_wrapper',helper,'    pass'),('skip_failed','if parsed.get("success") is False:','if False:'),('skip_unmapped','if parsed.get("success") is None:','if False:'),('unmapped_status','db.update_custom_gateway_invoice_status(invoice["id"], "pending")','db.update_custom_gateway_invoice_status(invoice["id"], "failed")')]:
        yield name,change(ref,entry,lambda s:once(s,b,a))
    yield 'late_guard',change(ref,entry,lambda s:once(once(s,GUARD,''),helper,GUARD+helper))
    for name,status in [('completed_earlyreturn','completed'),('expired_earlyreturn','expired'),('rejected_earlyreturn','rejected')]:
        yield name,change(ref,entry,lambda s:once(s,log,f'    if invoice["status"] == "{status}":\n        return {{"status": "ok"}}\n'+log))
    # Only negative-response write (first of two) is altered; amount mismatch is outside packet bounds.
    def wrongfailed(s):
        b='db.update_custom_gateway_invoice_status(invoice["id"], "failed")';assert s.count(b)==2
        return s.replace(b,'db.update_custom_gateway_invoice_status(invoice["id"], "pending")',1)
    yield 'failed_status',change(ref,entry,wrongfailed)
    yield 'wrapper_repeat',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,'if invoice["status"] == "completed":','if False:'))
    statusline='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")'
    yield 'skip_status',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,statusline,'    pass'))
    yield 'helper_before_status',change(ref,'_complete_custom_gateway_payment',lambda s:once(once(s,statusline,''),'    await _complete_generic_gateway_payment(db, tenant, invoice)','    await _complete_generic_gateway_payment(db, tenant, invoice)\n'+statusline))
    yield 'helper_before_log',change(ref,entry,lambda s:once(once(s,helper,''),log,helper+'\n'+log))
    yield 'swallow_log',change(ref,entry,lambda s:once(s,log,'    try:\n    '+log.replace('\n','\n    ')+'\n    except RuntimeError:\n        return {"status": "ok"}'))
    yield 'swallow_status',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,statusline,'    try:\n    '+statusline+'\n    except RuntimeError:\n        return'))
    line='    await _complete_generic_gateway_payment(db, tenant, invoice)'
    yield 'swallow_generic_helper',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        pass'))
    for name,b in [('swallow_failed_status','        db.update_custom_gateway_invoice_status(invoice["id"], "failed")'),('swallow_unmapped_status','        db.update_custom_gateway_invoice_status(invoice["id"], "pending")')]:
        def wrap(s):
            expected=2 if name=='swallow_failed_status' else 1;assert s.count(b)==expected
            a='        try:\n    '+b+'\n        except RuntimeError:\n            return {"status": "ok"}'
            return s.replace(b,a,1)
        yield name,change(ref,entry,wrap)

def variants(web):
    for item in original_variants(web):yield item
    ref=next(original_variants(web))[1];entry='api_custom_gateway_webhook'
    for name,b,a in [('amount_bypass','if not _gateway_amount_ok(config, invoice, parsed.get("amount")):','if False:'),('failed_earlyreturn','    parsed = gw.parse_webhook(body, query)','    parsed = gw.parse_webhook(body, query)')]:
        if name=='failed_earlyreturn':continue
        yield name,change(ref,entry,lambda s:once(s,b,a))
    for name,value in [('strict',0),('loose',2)]:
        yield name,change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)',f'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], {value})'))
    yield 'missing_amount',change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)','return paid_amount is not None and payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)'))
    log='        db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True, status="amount_mismatch",\n                              error=f"مبلغ پرداختی ({parsed.get(\'amount\')}) با مبلغ فاکتور "\n                                    f"({invoice[\'amount_toman\']}) هم\u200cخوانی ندارد.",\n                              raw_body=json.dumps(body, ensure_ascii=False))'
    yield 'skip_mismatch_log',change(ref,entry,lambda s:once(s,log,'        pass'))
    yield 'swallow_mismatch_log',change(ref,entry,lambda s:once(s,log,'        try:\n'+''.join('    '+l+'\n' for l in log.splitlines())+'        except RuntimeError:\n            return {"status":"ok"}'))
    def mismatch_status(s):
        b='        db.update_custom_gateway_invoice_status(invoice["id"], "failed")';assert s.count(b)==2
        i=s.rindex(b);return s[:i]+s[i:].replace(b,'        db.update_custom_gateway_invoice_status(invoice["id"], "pending")',1)
    yield 'mismatch_status',change(ref,entry,mismatch_status)
    def swallow_mismatch_status(s):
        b='        db.update_custom_gateway_invoice_status(invoice["id"], "failed")';assert s.count(b)==2
        i=s.rindex(b);return s[:i]+s[i:].replace(b,'        try:\n    '+b+'\n        except RuntimeError:\n            return {"status":"ok"}',1)
    yield 'swallow_mismatch_status',change(ref,entry,swallow_mismatch_status)
    yield 'failed_earlyreturn',change(ref,entry,lambda s:once(s,'    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n                          status=str', '    if invoice["status"] == "failed":\n        return {"status":"ok"}\n    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n                          status=str'))
