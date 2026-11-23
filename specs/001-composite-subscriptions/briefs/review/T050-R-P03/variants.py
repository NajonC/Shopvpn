"""C20/C21 actual source-body admission and exact positive observable mutations."""
import ast
SOURCES=['handlers_admin.py','miniapp/server.py','noapay_payment.py','database.py']
def edit(s,fn,old,new):
 ns=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(ns)==1
 n=ns[0];lines=s.splitlines(True);b=''.join(lines[n.lineno-1:n.end_lineno]);assert b.count(old)==1,(fn,old,b.count(old))
 return ''.join(lines[:n.lineno-1])+b.replace(old,new,1)+''.join(lines[n.end_lineno:])
ADMIN='cb_check_noapay_invoice';IPN='api_nowpayments_ipn'
APRE='''        _order = db.get_order(invoice['ref_id']) if invoice['kind'] == 'order' else None
        _product = db.get_product(_order['product_id']) if _order else None
'''
IPRE='''        _order = db.get_order(invoice['ref_id']) if invoice['kind'] == 'order' else None
        _product = db.get_product(_order['product_id']) if _order else None
'''
def kind(obj):return f"({obj}['service_kind'] if {obj} is not None and 'service_kind' in {obj}.keys() else None)"
COND=kind('_order')+" == 'composite' or "+kind('_product')+" == 'composite'"
AG='        if '+COND+":\n            return await call.answer('composite_unsupported', show_alert=True)\n"
IG='        if '+COND+":\n            raise HTTPException(403, 'composite_unsupported')\n"
AA='        await call.answer("در حال بررسی...")\n'
IA='''        await asyncio.to_thread(
            db.merge_extra_invoice_meta, invoice["id"],
            {"payment_id": str(payment_id), "payment_status": str(body.get("payment_status") or "")},
        )
'''
def variants(a,i,p,d):
 ar=edit(a,ADMIN,AA,APRE+AG+AA);ir=edit(i,IPN,IA,IPRE+IG+IA);ref=[ar,ir,p,d]
 yield 'reference',*ref
 for prefix,idx,fn,g in [('noapay',0,ADMIN,AG),('ipn',1,IPN,IG)]:
  def changed(old,new):
   v=list(ref);v[idx]=edit(v[idx],fn,old,new);return v
  yield prefix+'_omit',*changed(g,'')
  v=changed(g,'')
  anchor='        result = await noapay_payment.try_verify_and_finalize(db, invoice)\n' if prefix=='noapay' else IA
  v[idx]=edit(v[idx],fn,anchor,anchor+g);yield prefix+'_late',*v
  yield prefix+'_reason',*changed("'composite_unsupported'","'unsupported'")
  for marker,extra in [('legacy',kind("_order")+" == 'legacy'"),('missing',"_order is not None and 'service_kind' not in _order.keys()"),('unrelated',"any("+kind("db.get_product(p['id'])")+" == 'composite' for p in db.get_all_products())")]:
   yield prefix+'_strict_'+marker,*changed(COND,'('+COND+') or ('+extra+')')
 for name,idx,fn,old,new in [
 ('noapay_invoice',0,ADMIN,'try_verify_and_finalize(db, invoice)','try_verify_and_finalize(db, db.get_noapay_invoice(invoice_id-1))'),
 ('noapay_order_ref',0,ADMIN,'finalize_paid_order(db, bot, invoice["ref_id"])','finalize_paid_order(db, bot, invoice["ref_id"]+1)'),
 ('noapay_topup_ref',0,ADMIN,'finalize_paid_topup(db, invoice["ref_id"])','finalize_paid_topup(db, invoice["ref_id"]+1)'),
 ('noapay_message',0,ADMIN,'await call.message.answer(text)','await call.message.answer("wrong")'),
 ('noapay_remote_token',2,'try_verify_and_finalize','get_invoice(api_key, invoice_token)','get_invoice(api_key, "synthetic-decoy")'),
 ('noapay_status',2,'try_verify_and_finalize','db.update_noapay_invoice_status(invoice_token, "completed")','db.update_noapay_invoice_status(invoice_token, "pending")'),
 ('noapay_owner',2,'finalize_paid_order','order["product_id"], order["user_id"], quantity','order["product_id"], 5002, quantity'),
 ('noapay_quantity',2,'finalize_paid_order','order["product_id"], order["user_id"], quantity','order["product_id"], order["user_id"], quantity+1'),
 ('noapay_delivery_recipient',2,'finalize_paid_order','bot, order["user_id"], product["name"]','bot, 5002, product["name"]'),
 ('ipn_invoice',1,IPN,'db.merge_extra_invoice_meta, invoice["id"]','db.merge_extra_invoice_meta, invoice["id"]-1'),
 ('ipn_payment_id',1,IPN,'"payment_id": str(payment_id)','"payment_id": "wrong"'),
 ('ipn_payment_status',1,IPN,'str(body.get("payment_status") or "")','"wrong"'),
 ('ipn_payment_id_type',1,IPN,'"payment_id": str(payment_id)','"payment_id": payment_id'),
 ('ipn_drop_keys',3,'merge_extra_invoice_meta','meta.update(updates)','meta = dict(updates)'),
 ('ipn_change_status',3,'merge_extra_invoice_meta','UPDATE extra_gateway_invoices SET meta=?, updated_at=? WHERE id=?',"UPDATE extra_gateway_invoices SET status='completed', meta=?, updated_at=? WHERE id=?"),
 ]:
  v=list(ref);v[idx]=edit(v[idx],fn,old,new);yield name,*v

 # Move actual completion write before verification, keeping the same call count.
 v=list(ref);v[2]=edit(v[2],'try_verify_and_finalize','    db.update_noapay_invoice_status(invoice_token, "completed")\n','');v[2]=edit(v[2],'try_verify_and_finalize','    try:\n        remote =','    db.update_noapay_invoice_status(invoice_token, "completed")\n    try:\n        remote =');yield 'noapay_status_before_remote',*v
 # Move final admin publication before execution of actual finalizer; keep one message.
 old='            if invoice["kind"] == "wallet_topup":\n                text = await noapay_payment.finalize_paid_topup(db, invoice["ref_id"])\n            else:\n                text = await noapay_payment.finalize_paid_order(db, bot, invoice["ref_id"])\n            await call.message.answer(text)\n'
 new='            if invoice["kind"] == "wallet_topup":\n                pending = noapay_payment.finalize_paid_topup(db, invoice["ref_id"])\n                text = f"✅ پرداخت تایید شد و {db.get_topup(invoice[\'ref_id\'])[\'amount\']:,} تومان به کیف پول کاربر اضافه شد."\n            else:\n                pending = noapay_payment.finalize_paid_order(db, bot, invoice["ref_id"])\n                text = "✅ پرداخت تایید شد و کانفیگ تحویل داده شد."\n            try:\n                await call.message.answer(text)\n            finally:\n                await pending\n'
 v=list(ref);v[0]=edit(v[0],ADMIN,old,new);yield 'noapay_message_before_finalize',*v

 # Reference defects are tracked separately from behavioral guard evidence.
 for prefix,idx,fn in [('noapay',0,ADMIN),('ipn',1,IPN)]:
  for obj in ['_order','_product']:
   v=list(ref);v[idx]=edit(v[idx],fn,kind(obj),f"({obj} or {{}}).get('service_kind')")
   yield 'row_regression_'+prefix+obj,*v
