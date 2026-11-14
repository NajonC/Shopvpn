"""Independent custom-wrapper reference; no production implementation change."""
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
    entry='_complete_custom_gateway_payment';check='    if invoice["status"] == "completed":';update='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")';helper='    await _complete_generic_gateway_payment(db, tenant, invoice)'
    ref=change(web,entry,lambda s:once(s,check,GUARD+check))
    yield 'reference',ref
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('guard_overstrict','selected["service_kind"] == "composite"','selected["service_kind"] == "legacy" or selected is not None'),('kind_scope','if invoice["kind"] == "order":','if True:'),('repeat',check,'    if False:'),('terminal_overstrict',check,'    if invoice["status"] in ("completed", "expired", "rejected"):'),('skip_status',update,'    pass'),('wrong_id',update,update.replace('invoice["id"]','invoice["id"]+1')),('wrong_status',update,update.replace('"completed"','"pending"')),('skip_helper',helper,'    pass'),('helper_before_status',update+'\n'+helper,helper+'\n'+update)]:
        yield name,change(ref,entry,lambda s:once(s,b,a))
    yield 'late_status_guard',change(ref,entry,lambda s:once(once(s,GUARD,''),helper,GUARD+helper))
    yield 'late_repeat_guard',change(ref,entry,lambda s:once(once(s,GUARD,''),update,GUARD+update))
    for name,line in [('swallow_status',update),('swallow_helper',helper)]:
        yield name,change(ref,entry,lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        return'))
    fresh='    if db.get_custom_gateway_invoice(invoice["id"])["status"] == "completed":\n        return\n'
    yield 'stale_fresh_dedup',change(ref,entry,lambda s:once(s,update,fresh+update))
