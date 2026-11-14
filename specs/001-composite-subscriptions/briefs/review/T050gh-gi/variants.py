"""Custom return independent early admission reference and rule mutations."""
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
    entry='api_custom_gateway_return';anchor='    gw = payment_engine.GenericGateway(config)'
    ref=change(web,entry,lambda s:once(s,anchor,GUARD+'\n'+anchor));yield 'reference',ref
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected is not None'),('kind_scope','if invoice["kind"] == "order":','if True:'),('skip_verify','result = await gw.verify(','result = await gw.verify(')]:
        if name=='skip_verify':continue
        yield name,change(ref,entry,lambda s:once(s,b,a))
    yield 'late_guard',change(ref,entry,lambda s:once(once(s,GUARD,''),'    if ok:\n',GUARD+'    if ok:\n'))
    for name,b,a in [('amount_bypass','if ok and not _gateway_amount_ok(config, invoice, result.get("amount")):','if False:'),('ignore_success','ok = bool(result.get("success"))','ok = True'),('disabled_always_ok','ok = invoice["status"] == "completed"','ok = True'),('disabled_never_ok','ok = invoice["status"] == "completed"','ok = False'),('skip_helper','        await _complete_custom_gateway_payment(db, tenant, invoice)','        pass'),('wrong_failed_status','db.update_custom_gateway_invoice_status(invoice["id"], "failed")','db.update_custom_gateway_invoice_status(invoice["id"], "pending")'),('wrong_amount_arg','amount=verify_amount,','amount=1,'),('wrong_ref','gateway_ref=invoice["gateway_ref"] or ""','gateway_ref="wrong"'),('wrong_order_id','order_id=invoice["txn_id"]','order_id="wrong"'),('wrong_tenant','tenant_id=tenant.tenant_id or "main"','tenant_id="wrong"'),('wrong_fallback','verify_amount = invoice["amount_toman"]','verify_amount = 1'),('wrong_404','status_code=404','status_code=200'),('swallow_engine','success_text = f"خطا در استعلام پرداخت: {e}"','success_text = "wrong"')]:
        yield name,change(ref,entry,lambda s:once(s,b,a))
    for name,value in [('strict',0),('loose',2)]:
        yield name,change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)',f'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], {value})'))
    yield 'missing_amount',change(ref,'_gateway_amount_ok',lambda s:once(s,'return payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)','return paid_amount is not None and payment_engine.amounts_match(paid_amount, invoice["amount_toman"], tolerance)'))
    for name,b,a in [('wrapper_repeat','if invoice["status"] == "completed":','if False:'),('skip_status','    db.update_custom_gateway_invoice_status(invoice["id"], "completed")','    pass')]:
        yield name,change(ref,'_complete_custom_gateway_payment',lambda s:once(s,b,a))
    line='        await _complete_custom_gateway_payment(db, tenant, invoice)'
    yield 'swallow_helper',change(ref,entry,lambda s:once(s,line,'        try:\n    '+line+'\n        except RuntimeError:\n            pass'))
    # Broad runtime swallow intentionally checks compute, remote, status and helper propagation.
    node=next(n for n in ast.parse(ref).body if isinstance(n,ast.AsyncFunctionDef) and n.name==entry)
    def swallow(s):
        start=s.index('    gw =');return s[:start]+'    try:\n'+''.join('    '+l if l.strip() else l for l in s[start:].splitlines(True))+'\n    except RuntimeError:\n        return HTMLResponse("swallowed")\n'
    yield 'swallow_runtime',change(ref,entry,swallow)

def variants(web):
    excluded={'kind_scope','disabled_always_ok','disabled_never_ok','wrong_404','swallow_runtime','swallow_helper'}
    for item in original_variants(web):
        if item[0] not in excluded:yield item
    ref=next(original_variants(web))[1]
    for name,entry,line in [('swallow_compute','api_custom_gateway_return','                computed = await custom_gateway_payment.compute_send_amount(db, config, invoice["amount_toman"])'),('swallow_remote','api_custom_gateway_return','            result = await gw.verify(')]:
        if name=='swallow_compute':
            replacement='                try:\n    '+line+'\n                except RuntimeError:\n                    computed = {"amount": 18000}'
            yield name,change(ref,entry,lambda s:once(s,line,replacement))
        else:
            block='            result = await gw.verify(\n                amount=verify_amount, amount_toman=invoice["amount_toman"],\n                order_id=invoice["txn_id"], gateway_ref=invoice["gateway_ref"] or "",\n                query=query, tenant_id=tenant.tenant_id or "main",\n            )'
            yield name,change(ref,entry,lambda s:once(s,block,'            try:\n'+''.join('    '+l+'\n' for l in block.splitlines())+'            except RuntimeError:\n                result = {"success": True, "amount": 891}'))
    for name,line in [('swallow_status','    db.update_custom_gateway_invoice_status(invoice["id"], "completed")'),('swallow_helper','    await _complete_generic_gateway_payment(db, tenant, invoice)')]:
        yield name,change(ref,'_complete_custom_gateway_payment',lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        pass'))
