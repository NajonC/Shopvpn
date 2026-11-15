"""Finite callback admission reference plus independent money/delivery mutations."""
import ast
SOURCES=['miniapp/server.py','database.py']
def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def change(s,name,fn):
    nodes=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];assert len(nodes)==1,name
    n=nodes[0];lines=s.splitlines(keepends=True);start=sum(map(len,lines[:n.lineno-1]));end=sum(map(len,lines[:n.end_lineno]));return s[:start]+fn(s[start:end])+s[end:]
GUARD='''        with db._get_conn() as conn:
            req = conn.execute("SELECT * FROM reseller_requests WHERE id=?", (invoice["ref_id"],)).fetchone()
            product = conn.execute("SELECT * FROM products WHERE id=?", (req["supply_product_id"],)).fetchone() if req is not None and req["supply_product_id"] else None
            def marked(row):
                return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
            if marked(req) or marked(product):
                raise ValueError("composite_unsupported")
'''
def variants(web,db):
    entry='_complete_custom_gateway_payment'
    admission='    if invoice["kind"] == "reseller_request":\n'+GUARD
    call='    await _complete_generic_gateway_payment(db, tenant, invoice)'
    ref=change(web,entry,lambda s:once(s,'    if invoice["status"] == "completed":',admission+'    if invoice["status"] == "completed":'))
    yield 'reference',ref,db
    for name,b,a in [('omit_guard',admission,''),('request_alias','marked(req) or marked(product)','marked(product)'),('product_alias','marked(req) or marked(product)','marked(req)'),('reason','composite_unsupported','unsupported'),('overstrict','marked(req) or marked(product)','req is not None'),('skip_dispatch',call,'    pass'),('wrong_ref',call,'    await _complete_generic_gateway_payment(db, tenant, dict(invoice, ref_id=invoice["ref_id"]+1))'),('skip_status','    db.update_custom_gateway_invoice_status(invoice["id"], "completed")','    pass'),('repeat_gate','if invoice["status"] == "completed":','if False:'),('wrong_invoice_id','db.update_custom_gateway_invoice_status(invoice["id"], "completed")','db.update_custom_gateway_invoice_status(invoice["id"]+1, "completed")')]:
        yield name,change(ref,entry,lambda s:once(s,b,a)),db
    yield 'ignore_false',change(ref,'_complete_reseller_gateway_payment',lambda s:once(s,'if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id):','if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id) and False:')),db
    helper='_complete_reseller_gateway_payment'
    for name,b,a in [('skip_delivery','            await session.post(','            return True\n            await session.post('),('recipient','"chat_id": req["user_id"]','"chat_id": invoice["user_id"]'),('token','{tenant.bot_token}','wrong-token'),('text','نمایندگی شما فعال شد','نمایندگی شما غیرفعال شد'),('markup','resreq_continue:{request_id}','wrong:{request_id}'),('propagate_delivery','except Exception:','except ValueError:')]:yield name,change(ref,helper,lambda s:once(s,b,a)),db
    fn='complete_reseller_request_gateway_payment'
    for name,b,a in [('status', 'next_status = "completed" if simple else "awaiting_bot_info"','next_status = "awaiting_bot_info"'),('wrong_owner','self.switch_agent_tier(req["user_id"], req["tier_code"])','self.switch_agent_tier(9999, req["tier_code"])'),('commission','percent = int(req["commission_percent"] or tier["commission_min"] or 10)','percent = 99'),('skip_enable','self.enable_inline_reseller(req["user_id"], percent)','pass'),('skip_tier','self.set_user_reseller_tier(req["user_id"], req["tier_code"], int(req["discount_percent"]) if req["tier_code"] == "silver" and req["discount_percent"] is not None else None)','pass'),('early_return','        if req["tier_code"]:', '        return False\n        if req["tier_code"]:'),('status_guard','req["status"] != "awaiting_payment"','req["status"] not in ("awaiting_payment", "completed", "awaiting_bot_info", "pending_review")')]:
        def edit(s):
            if name=='skip_tier':assert s.count(b)==2;return s.replace(b,a)
            if name=='status_guard':return once(once(s,b,a),"AND status='awaiting_payment'",'')
            return once(s,b,a)
        yield name,ref,change(db,fn,edit)
