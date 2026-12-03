"""R50 typed admission before poll bookkeeping, real source body variants."""
import ast
SOURCES=['extra_gateway_payment.py'];EXPECT={}
HELPER='\ndef _r31_blocked_fixed(db, kind, ref_id):\n    if kind != "reseller_request":\n        return False\n    with db._get_conn() as conn:\n        product = conn.execute("SELECT p.service_kind FROM reseller_requests r JOIN products p ON p.id=r.supply_product_id WHERE r.id=? AND r.supply_model=\'fixed_product\'", (int(ref_id),)).fetchone()\n    return product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite"\n\n'
WRONG_ORDER='\ndef _r31_wrong_order(db, kind, ref_id):\n    if kind != "reseller_request":\n        return False\n    order = db.get_order(ref_id)\n    product = db.get_product(order["product_id"]) if order is not None else None\n    return any(row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite" for row in (order, product))\n\n'
BIND='_r31_blocked_fixed, db, invoice["kind"], invoice["ref_id"]'
GATE='''                if await asyncio.to_thread('''+BIND+'''):
                    await bot.send_message(invoice["user_id"], "Unsupported composite fixed-request polling")
                    continue
'''
ANCHOR='                seen = last_checked.get(invoice["id"], 0)'
BOUND='selected poll admission before processor and bounded continuation'
CACHE='explicit selected poll refusal before protected cache insertion'
EXACT='selected poll exact invoice cache before processor then exact buyer send and final cache'
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
    n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.AsyncFunctionDef) and n.name==name];lines=s.splitlines(keepends=True)
    out=''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:]);ast.parse(out);return out

def variants(payment):
    ref=change(HELPER+payment,'poll_loop',lambda s:once(s,ANCHOR,GATE+ANCHOR));yield 'reference',ref
    def emit(label,fn,mode,reason,helper=''):
        out=helper+change(ref,'poll_loop',fn);assert out!=ref;ast.parse(out);EXPECT[label]=[('poll',mode,reason)];return label,out
    yield emit('omit',lambda s:once(s,GATE,''),'protected',BOUND)
    yield emit('invoice_namespace',lambda s:once(s,BIND,BIND.replace('invoice["ref_id"]','invoice["id"]')),'protected',BOUND)
    yield emit('wrong_ref',lambda s:once(s,BIND,BIND+'+1'),'protected',BOUND)
    yield emit('order_namespace',lambda s:once(s,BIND,BIND.replace('_r31_blocked_fixed','_r31_wrong_order')),'protected',BOUND,WRONG_ORDER)
    yield emit('strict',lambda s:once(s,'if await asyncio.to_thread('+BIND+'):','if invoice["kind"] == "reseller_request":'),'legacy',BOUND)
    yield emit('kind_collision',lambda s:once(s,BIND,BIND.replace('invoice["kind"]','"reseller_request"')),'wallet_collision',BOUND)
    for label,modified,mode in [
        ('unrelated',HELPER.replace('p.id=r.supply_product_id','1=1').replace("WHERE r.id=? AND r.supply_model='fixed_product'","WHERE r.id=? AND r.supply_model='fixed_product' AND p.service_kind='composite'"),'unrelated_request'),
        ('nonfixed',HELPER.replace(" AND r.supply_model='fixed_product'",''),'nonfixed')]:
        helper=modified.replace('_r31_blocked_fixed','_r31_wrong_selection')
        yield emit(label,lambda s:once(s,BIND,BIND.replace('_r31_blocked_fixed','_r31_wrong_selection')),mode,BOUND,helper)
    yield emit('reason',lambda s:once(s,'Unsupported composite fixed-request polling','Unavailable'),'protected',CACHE)
    cache='                last_checked[invoice["id"]] = now'
    process='                result, text = await process_invoice(db, bot, invoice)'
    yield emit('late_cache',lambda s:once(once(s,GATE,''),cache,cache+'\n'+GATE.rstrip()),'protected',CACHE)
    yield emit('late_processor',lambda s:once(once(s,GATE,''),process,process+'\n'+GATE.rstrip()),'protected',BOUND)
    yield emit('poison_protected_cache',lambda s:once(s,'                    await bot.send_message(invoice["user_id"], "Unsupported composite fixed-request polling")','                    last_checked[invoice["id"]] = now\n                    await bot.send_message(invoice["user_id"], "Unsupported composite fixed-request polling")'),'protected',CACHE)
    for label,a,b,reason in [
        ('stop_batch',GATE,GATE.replace('                    continue','                    break'),BOUND),
        ('refusal_recipient','bot.send_message(invoice["user_id"], "Unsupported composite fixed-request polling")','bot.send_message(invoice["user_id"]+1, "Unsupported composite fixed-request polling")',CACHE),
        ('processor_invoice','process_invoice(db, bot, invoice)','process_invoice(db, bot, dict(invoice, id=invoice["id"]+1))',BOUND),
        ('processor_bot','process_invoice(db, bot, invoice)','process_invoice(db, None, invoice)',EXACT),
        ('success_recipient','bot.send_message(invoice["user_id"], text)','bot.send_message(invoice["ref_id"], text)',EXACT),
        ('success_text','bot.send_message(invoice["user_id"], text)','bot.send_message(invoice["user_id"], "wrong-result")',EXACT),
        ('cache_ref_namespace','last_checked[invoice["id"]] = now','last_checked[invoice["ref_id"]] = now',EXACT),
        ('cache_wrong_clock','last_checked[invoice["id"]] = now','last_checked[invoice["id"]] = now+1',EXACT),
        ('omit_expire','await asyncio.to_thread(db.expire_stale_extra_invoices)','pass','bounded poll real housekeeping changes only exact eligible stale and terminal rows'),
        ('purge_age','db.purge_old_extra_invoices, 7','db.purge_old_extra_invoices, 1','bounded poll real expire purge7 list100 order and exact SQL outcomes'),
        ('list_limit','db.list_open_extra_invoices, 100','db.list_open_extra_invoices, 50','bounded poll real expire purge7 list100 order and exact SQL outcomes')]:
        yield emit(label,lambda s,a=a,b=b:once(s,a,b),'protected' if label in ('stop_batch','refusal_recipient') else 'legacy',reason)
    yield emit('cache_after_processor',lambda s:once(once(s,cache+'\n',''),process,process+'\n'+cache),'legacy',EXACT)
