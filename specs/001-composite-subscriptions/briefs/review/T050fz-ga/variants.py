"""SMS admission reference and independent rule mutations; scratch execution only."""
import ast
SOURCES=['miniapp/server.py','card_to_card_payment.py']
def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def change(s,name,fn):
    node=next(n for n in ast.parse(s).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    lines=s.splitlines(True);return ''.join(lines[:node.lineno-1])+fn(''.join(lines[node.lineno-1:node.end_lineno]))+''.join(lines[node.end_lineno:])
GUARD='''    candidate = db.get_pending_card_to_card_invoice_by_amount(amount_toman)
    if candidate and candidate["kind"] == "order":
        selected_order = db.get_order(candidate["ref_id"])
        selected_product = db.get_product(selected_order["product_id"]) if selected_order and selected_order["product_id"] else None
        for selected in (selected_order, selected_product):
            if selected and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
                raise HTTPException(403, "composite_unsupported")
'''
def web_variants(web):
    entry='api_sms_forwarder_webhook';anchor='    invoice = card_to_card_payment.match_and_complete('
    helper='    await _complete_generic_gateway_payment(db, tenant, invoice)'
    ref=change(web,entry,lambda s:once(s,anchor,GUARD+'\n'+anchor));yield 'reference',ref
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected is not None'),('kind_scope','candidate and candidate["kind"] == "order"','candidate'),('skip_helper',helper,'    pass'),('token_bypass','if not expected_token or not x_webhook_token or not hmac.compare_digest(x_webhook_token, expected_token):','if False:'),('unit','rial_to_toman(parsed_amount, unit)','rial_to_toman(parsed_amount, "toman")'),('metadata','sender=body.get("sender"), body=body.get("body")','sender=None, body=None'),('device','device_id=body.get("device_id")','device_id=None'),('wrong_txn','txn_id=str(invoice["id"])','txn_id="wrong"'),('wrong_verified','verified=True,\n                          status="matched"','verified=False,\n                          status="matched"'),('wrong_status','status="matched", raw_body','status="no_match", raw_body')]:
        yield name,change(ref,entry,lambda s:once(s,b,a))
    yield 'late_guard',change(ref,entry,lambda s:once(once(s,GUARD,''),helper,GUARD+helper))
    yield 'swallow_helper',change(ref,entry,lambda s:once(s,helper,'    try:\n    '+helper+'\n    except RuntimeError:\n        pass'))
    log='    db.log_webhook_event(gateway="card_to_card_sms", txn_id=str(invoice["id"]), verified=True,\n                          status="matched", raw_body=json.dumps(body, ensure_ascii=False))'
    yield 'skip_log',change(ref,entry,lambda s:once(s,log,'    pass'))
    yield 'helper_before_log',change(ref,entry,lambda s:once(s,log+'\n'+helper,helper+'\n'+log))


def variants(web,card):
    reference=None
    for name,w in web_variants(web):
        if name=='reference':reference=w
        yield name,w,card
    entry='match_and_complete'
    for name,b,a in [
        ('skip_expiry','    db.expire_stale_card_to_card_invoices()','    pass'),
        ('wrong_amount','get_pending_card_to_card_invoice_by_amount(amount_toman)','get_pending_card_to_card_invoice_by_amount(amount_toman+1)'),
        ('skip_complete','    db.complete_card_to_card_invoice(invoice["id"], sender=sender, body=body, device_id=device_id)','    pass'),
        ('wrong_invoice','complete_card_to_card_invoice(invoice["id"]','complete_card_to_card_invoice(invoice["id"]+1'),
        ('stale_return','    return db.get_card_to_card_invoice(invoice["id"])','    return invoice'),
    ]:
        yield name,reference,change(card,entry,lambda s:once(s,b,a))
    line='    db.complete_card_to_card_invoice(invoice["id"], sender=sender, body=body, device_id=device_id)'
    yield 'swallow_complete',reference,change(card,entry,lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        pass'))
