"""R45 bounded typed resolver and independently bound creation/payable variants."""
import ast
SOURCES=['extra_gateway_payment.py'];EXPECT={}
HELPER='''
def _r28_blocked_fixed(db, kind, ref_id):
    if kind != "reseller_request":
        return False
    with db._get_conn() as conn:
        product = conn.execute("SELECT p.service_kind FROM reseller_requests r JOIN products p ON p.id=r.supply_product_id WHERE r.id=? AND r.supply_model='fixed_product'", (int(ref_id),)).fetchone()
    return product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite"

'''
WRONG_ORDER='''
def _r28_wrong_order(db, kind, ref_id):
    if kind != "reseller_request":
        return False
    order = db.get_order(ref_id)
    product = db.get_product(order["product_id"]) if order is not None else None
    return any(row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite" for row in (order, product))

'''
CREATE='''    if await asyncio.to_thread(_r28_blocked_fixed, db, kind, ref_id):
        raise ExtraGatewayError("Unsupported composite fixed-request invoice")
'''
PAYABLE='''    if await asyncio.to_thread(_r28_blocked_fixed, db, kind, ref_id):
        return False
'''
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
    n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.AsyncFunctionDef) and n.name==name];lines=s.splitlines(keepends=True)
    out=''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:]);ast.parse(out);return out

def variants(payment):
    ref=HELPER+payment
    anchor='    existing = await asyncio.to_thread(db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id)'
    ref=change(ref,'create_invoice_for',lambda s:once(s,anchor,CREATE+anchor))
    ref=change(ref,'ref_still_payable',lambda s:once(s,'    ref_id = int(invoice["ref_id"])','    ref_id = int(invoice["ref_id"])\n'+PAYABLE.rstrip()))
    yield 'reference',ref
    def emit(caller,label,fn,entry,mode,reason,helper=''):
        name='create_invoice_for' if caller=='create' else 'ref_still_payable';out=helper+change(ref,name,fn);assert out!=ref;ast.parse(out)
        key=caller+'_'+label;EXPECT[key]=[(entry,mode,reason)];return key,out
    for caller,gate,entry in [('create',CREATE,'create_new'),('payable',PAYABLE,'payable')]:
        boundary='selected fixed-request invoice crossed' if caller=='create' else 'selected fixed-request payable admission'
        yield emit(caller,'omit',lambda s,g=gate:once(s,g,''),entry,'protected',boundary)
        yield emit(caller,'wrong_ref',lambda s:once(s,'_r28_blocked_fixed, db, kind, ref_id','_r28_blocked_fixed, db, kind, ref_id+1'),entry,'protected',boundary)
        yield emit(caller,'order_namespace',lambda s:once(s,'_r28_blocked_fixed, db, kind, ref_id','_r28_wrong_order, db, kind, ref_id'),entry,'protected',boundary,WRONG_ORDER)
        yield emit(caller,'strict',lambda s:once(s,'if await asyncio.to_thread(_r28_blocked_fixed, db, kind, ref_id):','if kind == "reseller_request":'),entry,'legacy','permitted selected fixed-request invoice remains admitted' if caller=='create' else 'selected fixed-request payable admission')
        yield emit(caller,'kind_collision',lambda s:once(s,'_r28_blocked_fixed, db, kind, ref_id','_r28_blocked_fixed, db, "reseller_request", ref_id'),entry,'wallet_collision','permitted selected fixed-request invoice remains admitted' if caller=='create' else 'selected fixed-request payable admission')
        # Substitute an uncorrelated/wrong-model resolver at only this caller.
        for label,modified,mode in [
            ('unrelated',HELPER.replace('p.id=r.supply_product_id','1=1').replace("WHERE r.id=? AND r.supply_model='fixed_product'","WHERE r.id=? AND r.supply_model='fixed_product' AND p.service_kind='composite'"),'unrelated_request'),
            ('nonfixed',HELPER.replace(" AND r.supply_model='fixed_product'",''),'nonfixed')]:
            helper=modified.replace('_r28_blocked_fixed','_r28_wrong_selection')
            yield emit(caller,label,lambda s:once(s,'_r28_blocked_fixed, db, kind, ref_id','_r28_wrong_selection, db, kind, ref_id'),entry,mode,'permitted selected fixed-request invoice remains admitted' if caller=='create' else 'selected fixed-request payable admission',helper)
    yield emit('create','reason',lambda s:once(s,'Unsupported composite fixed-request invoice','Unavailable'),'create_new','protected','explicit selected fixed-request invoice refusal')
    yield emit('create','late_lookup',lambda s:once(once(s,CREATE,''),anchor,anchor+'\n'+CREATE.rstrip()),'create_reuse','protected','selected fixed-request invoice crossed')
    yield emit('create','late_remote',lambda s:once(once(s,CREATE,''),'    invoice_id = await asyncio.to_thread(',CREATE+'    invoice_id = await asyncio.to_thread('),'create_new','protected','selected fixed-request invoice crossed')
    for label,a,b,entry,reason in [
        ('lookup_gateway','db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id','db.get_pending_extra_invoice_for_ref, "aqayepardakht", kind, ref_id','create_reuse','exact gateway kind reference lookup'),
        ('lookup_kind','db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id','db.get_pending_extra_invoice_for_ref, gateway, "wallet_topup", ref_id','create_reuse','exact gateway kind reference lookup'),
        ('lookup_ref','db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id','db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id+1','create_reuse','exact gateway kind reference lookup'),
        ('duplicate','    if existing:','    if False:','create_reuse','exact selected pending invoice reused'),
        ('tenant','db.get_setting("zarinpal_merchant_id", "").strip(), amount_toman,\n                callback_url(tenant_id, gateway), order_name','db.get_setting("zarinpal_merchant_id", "").strip(), amount_toman,\n                callback_url("wrong-tenant", gateway), order_name','create_new','exact selected tenant gateway amount'),
        ('remote_amount','db.get_setting("zarinpal_merchant_id", "").strip(), amount_toman,','db.get_setting("zarinpal_merchant_id", "").strip(), amount_toman+1,','create_new','exact selected tenant gateway amount'),
        ('remote_number','order_number = _order_number(kind, ref_id)','order_number = _order_number(kind, ref_id+1)','create_new','exact selected tenant gateway amount'),
        ('store_gateway','db.create_extra_invoice, gateway, kind, ref_id','db.create_extra_invoice, "aqayepardakht", kind, ref_id','create_new','exact selected invoice persistence arguments'),
        ('store_kind','db.create_extra_invoice, gateway, kind, ref_id','db.create_extra_invoice, gateway, "wallet_topup", ref_id','create_new','exact selected invoice persistence arguments'),
        ('store_ref','db.create_extra_invoice, gateway, kind, ref_id','db.create_extra_invoice, gateway, kind, ref_id+1','create_new','exact selected invoice persistence arguments'),
        ('store_buyer','gateway, kind, ref_id, tg_id, amount_toman','gateway, kind, ref_id, tg_id+1, amount_toman','create_new','exact selected invoice persistence arguments'),
        ('store_amount','tg_id, amount_toman, payable,','tg_id, amount_toman+1, payable,','create_new','exact selected invoice persistence arguments'),
        ('store_payable','tg_id, amount_toman, payable,','tg_id, amount_toman, payable+1,','create_new','exact selected invoice persistence arguments'),
        ('store_remote','created["remote_id"], order_number','"wrong-remote", order_number','create_new','exact selected invoice persistence arguments'),
        ('store_url','order_number, created["payment_url"], created["meta"]','order_number, "https://wrong.example.invalid", created["meta"]','create_new','exact selected invoice persistence arguments'),
        ('store_meta','created["payment_url"], created["meta"]','created["payment_url"], {}','create_new','exact selected invoice persistence arguments'),
        ('publication_id','db.get_extra_invoice, invoice_id','db.get_extra_invoice, invoice_id-1','create_new','one selected new invoice persisted')]:
        yield emit('create',label,lambda s,a=a,b=b:once(s,a,b),entry,'legacy',reason)
    yield emit('payable','late_true',lambda s:once(once(s,PAYABLE,''),'    return True','    return True\n'+PAYABLE.rstrip()),'payable','protected','selected fixed-request payable admission')
    yield emit('payable','early_claim',lambda s:once(s,PAYABLE,'    await asyncio.to_thread(db.claim_extra_invoice, invoice["id"])\n'+PAYABLE),'payable','protected','selected payable predicate has no claim')
    yield emit('payable','invoice_id',lambda s:once(s,'ref_id = int(invoice["ref_id"])','ref_id = int(invoice["id"])'),'payable','protected','selected fixed-request payable admission')
    yield emit('payable','wallet_ref',lambda s:once(s,'db.get_topup, ref_id','db.get_topup, invoice["id"]'),'payable','wallet_collision','selected fixed-request payable admission')
