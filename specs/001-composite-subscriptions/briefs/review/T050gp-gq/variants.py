"""Independent inline Plisio STOCK admission/effect/recovery mutations."""
import ast
SOURCES=['miniapp/server.py']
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
def variants(web):
    entry='api_plisio_webhook';verify='    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,' 
    guard='    invoice = db.get_crypto_invoice_by_txn(txn_id)\n'+GUARD.replace('if invoice["kind"]', 'if invoice and invoice["kind"]')
    ref=change(web,entry,lambda s:once(s,verify,guard+'\n'+verify));yield 'reference',ref
    for name,b,a in [('omit',guard,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected is not None'),('repeat_gate','if invoice["status"] == "completed":','if False:'),('log_verified','db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,','db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=False, status=status,'),('log_status','db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,','db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status="wrong",')]:
        yield name,change(ref,entry,lambda s:once(s,b,a))
    late='    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)'
    yield 'late_guard',change(ref,entry,lambda s:once(once(s,guard,''),late,late+'\n'+guard))
    # Restrict effect mutations to independent STOCK block, never an adjacent AUTO branch.
    marker='            quantity = order["quantity"] or 1\n            results = db.take_unused_configs'
    def stock(s,fn):
        i=s.index(marker);return s[:i]+fn(s[i:])
    for name,b,a in [('quantity','quantity = order["quantity"] or 1','quantity = 1'),('owner','take_unused_configs(order["product_id"], order["user_id"], quantity)','take_unused_configs(order["product_id"], invoice["user_id"], quantity)'),('skip_approve','db.approve_order(order_id, [r["id"] for r in results])','pass'),('wrong_config','[r["id"] for r in results]','[results[-1]["id"]]'),('skip_reward','db.reward_referrer_if_first_purchase(order["user_id"], order["final_price"] or (product["price"] if product else 0))','pass'),('reward_price','order["final_price"] or (product["price"] if product else 0)','invoice["amount_toman"]'),('delivery_price','final_price=order["final_price"]','final_price=invoice["amount_toman"]'),('delivery_owner','order["user_id"], product["name"] if product else "", [r["link"] for r in results]','invoice["user_id"], product["name"] if product else "", [r["link"] for r in results]'),('skip_release','db.release_order_claim(order_id)','pass'),('no_shortage_admins','admin_ids = db.list_admins()','admin_ids = []')]:
        yield name,change(ref,entry,lambda s:stock(s,lambda t:once(t,b,a)))
    # Claim is repeated in renewal/AUTO; address the last (STOCK) claim only.
    def claim(s):
        b='            if not db.claim_order(order_id):\n                return {"status": "ok"}';i=s.rindex(b)
        return s[:i]+s[i:].replace(b,'            if False:\n                return {"status": "ok"}',1)
    yield 'skip_claim',change(ref,entry,claim)
    for name,line in [('swallow_allocation','    results = db.take_unused_configs(order["product_id"], order["user_id"], quantity)'),('swallow_approve','        db.approve_order(order_id, [r["id"] for r in results])'),('swallow_reward','        db.reward_referrer_if_first_purchase(order["user_id"], order["final_price"] or (product["price"] if product else 0))'),('swallow_release','        db.release_order_claim(order_id)')]:
        line='        '+line
        indent=line[:len(line)-len(line.lstrip())]
        repl=indent+'try:\n    '+line+'\n'+indent+'except RuntimeError:\n'+indent+'    return {"status":"ok"}'
        yield name,change(ref,entry,lambda s:stock(s,lambda t:once(t,line,repl)))
