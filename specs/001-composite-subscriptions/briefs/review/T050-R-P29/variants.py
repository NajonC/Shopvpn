"""R46/R47 minimal caller-local reference and independent behavioral variants."""
import ast
SOURCES=['extra_gateway_payment.py'];EXPECT={}
HELPER='''
def _r29_blocked_fixed(db, kind, ref_id):
    if kind != "reseller_request":
        return False
    with db._get_conn() as conn:
        product = conn.execute("SELECT p.service_kind FROM reseller_requests r JOIN products p ON p.id=r.supply_product_id WHERE r.id=? AND r.supply_model='fixed_product'", (int(ref_id),)).fetchone()
    return product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite"

'''
WRONG_ORDER='''
def _r29_wrong_order(db, kind, ref_id):
    if kind != "reseller_request":
        return False
    order = db.get_order(ref_id)
    product = db.get_product(order["product_id"]) if order is not None else None
    return any(row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite" for row in (order, product))

'''
BIND='_r29_blocked_fixed, db, invoice["kind"], invoice["ref_id"]'
GATES={
 'check':'''    if await asyncio.to_thread('''+BIND+'''):
        return "error:Unsupported composite fixed-request check"
''',
 'process':'''    if await asyncio.to_thread('''+BIND+'''):
        return "error:Unsupported composite fixed-request processing", ""
''',
 'stars':'''    if await asyncio.to_thread('''+BIND+'''):
        return "Unsupported composite fixed-request Stars payment"
'''}
NAMES={'check':'check_invoice','process':'process_invoice','stars':'process_stars_payment'}
ANCHORS={'check':'    if invoice["status"] == "completed":','process':'    result = await check_invoice(db, invoice)','stars':'    await asyncio.to_thread(db.merge_extra_invoice_meta, invoice_id, {"charge_id": charge_id})'}
BOUND='selected fixed-request settlement crossed remote claim metadata handoff boundary'
POS='permitted selected settlement result and interface'
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
    n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.AsyncFunctionDef) and n.name==name];lines=s.splitlines(keepends=True)
    out=''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:]);ast.parse(out);return out

def variants(payment):
    ref=HELPER+payment
    for caller in NAMES:ref=change(ref,NAMES[caller],lambda s,c=caller:once(s,ANCHORS[c],GATES[c]+ANCHORS[c]))
    yield 'reference',ref
    def emit(caller,label,fn,entry,mode,reason,helper=''):
        out=helper+change(ref,NAMES[caller],fn);assert out!=ref;ast.parse(out)
        key=caller+'_'+label;EXPECT[key]=[(entry,mode,reason)];return key,out
    for caller,entry in [('check','check_paid'),('process','process'),('stars','stars')]:
        gate=GATES[caller]
        yield emit(caller,'omit',lambda s,g=gate:once(s,g,''),entry,'protected',BOUND)
        yield emit(caller,'invoice_namespace',lambda s:once(s,BIND,BIND.replace('invoice["ref_id"]','invoice["id"]')),entry,'protected',BOUND)
        yield emit(caller,'wrong_ref',lambda s:once(s,BIND,BIND+'+1'),entry,'protected',BOUND)
        yield emit(caller,'order_namespace',lambda s:once(s,BIND,BIND.replace('_r29_blocked_fixed','_r29_wrong_order')),entry,'protected',BOUND,WRONG_ORDER)
        yield emit(caller,'strict',lambda s:once(s,'if await asyncio.to_thread('+BIND+'):','if invoice["kind"] == "reseller_request":'),entry,'legacy',POS)
        yield emit(caller,'kind_collision',lambda s:once(s,BIND,BIND.replace('invoice["kind"]','"reseller_request"')),entry,'wallet_collision',POS)
        for label,modified,mode in [
            ('unrelated',HELPER.replace('p.id=r.supply_product_id','1=1').replace("WHERE r.id=? AND r.supply_model='fixed_product'","WHERE r.id=? AND r.supply_model='fixed_product' AND p.service_kind='composite'"),'unrelated_request'),
            ('nonfixed',HELPER.replace(" AND r.supply_model='fixed_product'",''),'nonfixed')]:
            helper=modified.replace('_r29_blocked_fixed','_r29_wrong_selection')
            yield emit(caller,label,lambda s:once(s,BIND,BIND.replace('_r29_blocked_fixed','_r29_wrong_selection')),entry,mode,POS,helper)
        reason='Unsupported composite fixed-request '+{'check':'check','process':'processing','stars':'Stars payment'}[caller]
        yield emit(caller,'reason',lambda s,r=reason:once(s,r,'Unavailable'),entry,'protected','explicit selected fixed-request settlement refusal')
    yield emit('check','late_remote',lambda s:once(once(s,GATES['check'],''),'        state = await _remote_state(db, invoice)','        state = await _remote_state(db, invoice)\n'+''.join('    '+line+'\n' for line in GATES['check'].splitlines()).rstrip()),'check_paid','protected',BOUND)
    yield emit('check','late_cache',lambda s:once(once(s,GATES['check'],''),'    if invoice["status"] in ("expired", "cancelled"):',GATES['check']+'    if invoice["status"] in ("expired", "cancelled"):'),'check_cached','protected','explicit selected fixed-request settlement refusal')
    yield emit('process','late_check',lambda s:once(once(s,GATES['process'],''),ANCHORS['process'],ANCHORS['process']+'\n'+GATES['process'].rstrip()),'process','protected',BOUND)
    yield emit('stars','late_merge',lambda s:once(once(s,GATES['stars'],''),ANCHORS['stars'],ANCHORS['stars']+'\n'+GATES['stars'].rstrip()),'stars','protected',BOUND)
    for label,a,b,reason in [
        ('claim_sibling','db.claim_extra_invoice, invoice["id"]','db.claim_extra_invoice, invoice["id"]-1','settlement sibling and colliding wallet invoice bytes retained'),
        ('skip_claim','claimed = await asyncio.to_thread(db.claim_extra_invoice, invoice["id"])','claimed = True','selected paid check remote arguments then exact invoice claim before verified_now'),
        ('remote_binding','_remote_state(db, invoice)','_remote_state(db, dict(invoice, ref_id=invoice["ref_id"]+1))','selected paid check remote arguments then exact invoice claim before verified_now'),
        ('result','return "verified_now" if claimed else "already_delivered"','return "already_delivered" if claimed else "verified_now"',POS)]:
        yield emit('check',label,lambda s,a=a,b=b:once(s,a,b),'check_paid','legacy',reason)
    for label,a,b,reason in [
        ('check_binding','check_invoice(db, invoice)','check_invoice(db, dict(invoice, id=invoice["id"]-1))','settlement sibling and colliding wallet invoice bytes retained'),
        ('deliver_binding','deliver(db, bot, invoice, notify_admins_fn)','deliver(db, bot, dict(invoice, id=invoice["id"]-1), notify_admins_fn)','process exact original invoice notifier and claimed persisted status at delivery'),
        ('notifier','deliver(db, bot, invoice, notify_admins_fn)','deliver(db, bot, invoice, None)','process exact original invoice notifier and claimed persisted status at delivery'),
        ('bot','deliver(db, bot, invoice, notify_admins_fn)','deliver(db, None, invoice, notify_admins_fn)','process exact original invoice notifier and claimed persisted status at delivery'),
        ('result','return result, text','return result, "wrong-result"',POS)]:
        yield emit('process',label,lambda s,a=a,b=b:once(s,a,b),'process','legacy',reason)
    charge='Stars claim observes exact selected persisted charge and pending state';delivery='Stars delivery observes actual selected claim and reread'
    for label,a,b,reason in [
        ('charge','{"charge_id": charge_id}','{"charge_id": "wrong-charge"}',charge),
        ('merge_sibling','db.merge_extra_invoice_meta, invoice_id,','db.merge_extra_invoice_meta, invoice_id-1,','settlement sibling and colliding wallet invoice bytes retained'),
        ('claim_sibling','db.claim_extra_invoice, invoice_id','db.claim_extra_invoice, invoice_id-1','settlement sibling and colliding wallet invoice bytes retained'),
        ('notifier','deliver(db, bot, invoice, notify_admins_fn)','deliver(db, bot, invoice, None)',delivery),
        ('bot','deliver(db, bot, invoice, notify_admins_fn)','deliver(db, None, invoice, notify_admins_fn)',delivery)]:
        yield emit('stars',label,lambda s,a=a,b=b:once(s,a,b),'stars','legacy',reason)
    claimblock='''    if not await asyncio.to_thread(db.claim_extra_invoice, invoice_id):
        return "✅ این پرداخت قبلاً ثبت و تحویل داده شده است."
'''
    yield emit('stars','merge_after_claim',lambda s:once(once(s,ANCHORS['stars']+'\n',''),claimblock,claimblock+ANCHORS['stars']+'\n'),'stars','legacy',charge)
    reread='    invoice = await asyncio.to_thread(db.get_extra_invoice, invoice_id)'
    def wrong_reread(s):
        assert s.count(reread)==2
        start=s.rfind(reread);return s[:start]+s[start:].replace(reread,reread.replace('invoice_id','invoice_id-1'),1)
    yield emit('stars','reread_sibling',wrong_reread,'stars','legacy',delivery)
    def late_claim(s):
        s=once(s,claimblock,'')
        return once(s,'        return await deliver(db, bot, invoice, notify_admins_fn)','        text = await deliver(db, bot, invoice, notify_admins_fn)\n'+''.join('    '+line+'\n' for line in claimblock.splitlines())+'        return text')
    yield emit('stars','delivery_before_claim',late_claim,'stars','legacy',delivery)
