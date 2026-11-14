"""Independent upstream Plisio guard, auth/parser/status/SQL fault mutations."""
import ast
def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def change(s,name,fn):
    n=next(n for n in ast.parse(s).body if isinstance(n,ast.AsyncFunctionDef) and n.name==name)
    lines=s.splitlines(True);return ''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:])
GUARD='''    if invoice["kind"] == "order":
        selected_order = db.get_order(invoice["ref_id"])
        selected_product = db.get_product(selected_order["product_id"]) if selected_order and selected_order["product_id"] else None
        for selected in (selected_order, selected_product):
            if selected and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
                raise HTTPException(403, "composite_unsupported")
'''

SOURCES=['miniapp/server.py','plisio_client.py']

def variants(web,client):
    entry='api_plisio_webhook'
    log='    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,'
    guard='    invoice = db.get_crypto_invoice_by_txn(txn_id)\n'+GUARD.replace('if invoice["kind"]','if invoice and invoice["kind"]')
    ref=change(web,entry,lambda s:once(s,log,guard+'\n'+log))
    yield 'reference',ref,client
    for name,b,a in [('omit',guard,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('overstrict','selected["service_kind"] == "composite"','selected is not None'),('terminal','if invoice["status"] == "completed":','if False:'),('pending_normalization','db.update_crypto_invoice_status(txn_id, "pending", currency=currency)','db.update_crypto_invoice_status(txn_id, status, currency=currency)'),('unknown_status','db.update_crypto_invoice_status(txn_id, status, currency=currency)','db.update_crypto_invoice_status(txn_id, "pending", currency=currency)'),('auth_bypass','if not plisio_client.verify_callback(_resolve_plisio_key(tenant.db), body):','if False:'),('wrong_key','_resolve_plisio_key(tenant.db), body','"synthetic-other-key", body'),('required_fields','if not txn_id or not status:','if False:'),('unknown_invoice','return {"status": "ignored"}','return {"status": "ok"}'),('parser_fallback','        form = await request.form()\n        body = dict(form)','        raise'),('valid_log_verified','db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,','db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=False, status=status,'),('invalid_log_verified','txn_id=body_txn_id, verified=False','txn_id=body_txn_id, verified=True'),('missing_error','error="داده‌ی کال‌بک ناقص است (txn_id/status خالی)."','error=None')]:
        yield name,change(ref,entry,lambda s:once(s,b,a)),client
    # Edit only pending status call, retaining the other status branches.
    yield 'currency',change(ref,entry,lambda s:once(s,'db.update_crypto_invoice_status(txn_id, "pending", currency=currency)','db.update_crypto_invoice_status(txn_id, "pending")')),client
    yield 'late_guard',change(ref,entry,lambda s:once(once(s,guard,''),'    if invoice["status"] == "completed":',guard+'\n    if invoice["status"] == "completed":')),client
    for name,b,a in [('unicode_signature','json.dumps(ordered, separators=(",", ":"), ensure_ascii=False)','json.dumps(ordered, separators=(",", ":"), ensure_ascii=True)'),('unsigned_accept','    if not verify_hash:\n        return False','    if not verify_hash:\n        return True'),('signature_compare','return hmac.compare_digest(computed, verify_hash)','return True')]:
        yield name,ref,once(client,b,a)
    for name,line in [('swallow_lookup','    invoice = db.get_crypto_invoice_by_txn(txn_id)'),('swallow_log',log+'\n                          raw_body=json.dumps(body, ensure_ascii=False))'),('swallow_status','        db.update_crypto_invoice_status(txn_id, "pending", currency=currency)')]:
        def transform(s):
            # Guard adds a lookup: target original post-log lookup.
            if name=='swallow_lookup':
                idx=s.rindex(line);head=s[:idx];tail=s[idx:]
            else:head='';tail=s
            indent=line[:len(line)-len(line.lstrip())]
            replacement=indent+'try:\n'+'\n'.join('    '+x for x in line.splitlines())+'\n'+indent+'except RuntimeError:\n'+indent+'    return {"status":"ok"}'
            assert tail.count(line)==1
            return head+tail.replace(line,replacement,1)
        yield name,change(ref,entry,transform),client
