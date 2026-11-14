"""Minimal early admission reference; independent caller and verifier mutations."""
import ast
SOURCES=['miniapp/server.py','noapay_payment.py']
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
def variants(web,pay):
    entry='api_noapay_webhook';anchor='    result = await noapay_payment.try_verify_and_finalize(db, invoice)'
    ref=change(web,entry,lambda s:once(s,anchor,GUARD+anchor))
    yield 'reference',ref,pay
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected["service_kind"] == "legacy" or selected is not None'),('signature','if not secret or not noapay_payment.verify_webhook_signature(secret, raw_body, signature):','if False:'),('verified_log','verified=(result == "verified_now")','verified=False'),('result_branch','if result != "verified_now":','if False:'),('refresh','    invoice = db.get_noapay_invoice_by_token(invoice_token)\n    await _complete','    await _complete'),('skip_complete','    await _complete_generic_gateway_payment(db, tenant, invoice)','    pass')]:
        yield name,change(ref,entry,lambda s:once(s,b,a)),pay
    late=change(ref,entry,lambda s:once(once(s,GUARD,''),anchor,anchor+'\n'+GUARD.rstrip()))
    yield 'late_guard',late,pay
    for name,b,a in [('repeat','if invoice_row["status"] == "completed":','if False:'),('remote_key','get_invoice(api_key, invoice_token)','get_invoice("wrong-key", invoice_token)'),('remote_token','get_invoice(api_key, invoice_token)','get_invoice(api_key, "wrong-token")'),('skip_status','db.update_noapay_invoice_status(invoice_token, "completed")','pass'),('terminal','remote_status in ("expired", "rejected")','remote_status == "expired"'),('pending','if remote_status != "completed":','if False:'),('fallback','remote_status or invoice_row["status"]','remote_status or "pending"'),('remote_swallow','return f"error:{e}"','raise')]:
        yield name,ref,change(pay,'try_verify_and_finalize',lambda s:once(s,b,a))
