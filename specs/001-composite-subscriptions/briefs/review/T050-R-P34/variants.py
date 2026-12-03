"""R55 selected typed invoice gate before actual registered global maintenance."""
import ast
SOURCES=['handlers_user.py'];EXPECT={}
HELPER='''
def _p34_blocked_invoice(db, invoice):
    def composite(row):
        return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
    rows = []
    if invoice["kind"] == "order":
        order = db.get_order(invoice["ref_id"])
        if order is not None and order["user_id"] == invoice["user_id"]:
            rows.append(order)
            if order["is_renewal"] and order["renewal_target_kind"] == "custom":
                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])
                rows.append(target)
                if target is not None and target["product_id"] is not None:
                    rows.append(db.get_custom_config_product(target["product_id"]))
            elif order["is_renewal"] and order["renewal_target_kind"] == "config":
                target = db.get_config_by_id(order["renewal_target_id"])
                if target is not None and target["assigned_user_id"] == invoice["user_id"]:
                    rows.append(target)
                    rows.append(db.get_product(target["product_id"]))
            elif order["is_custom_config"]:
                if order["custom_product_id"] is not None:
                    rows.append(db.get_custom_config_product(order["custom_product_id"]))
            elif order["product_id"]:
                rows.append(db.get_product(order["product_id"]))
    elif invoice["kind"] == "reseller_request":
        request = db.get_reseller_request(invoice["ref_id"])
        if request is not None and request["user_id"] == invoice["user_id"] and request["supply_model"] == "fixed_product":
            rows.append(request)
            rows.append(db.get_product(request["supply_product_id"]))
    return any(composite(row) for row in rows)

'''
FUNC='cb_check_card_auto';MAINTAIN='        await asyncio.to_thread(db.expire_stale_card_to_card_invoices)'
GUARD='''        if await asyncio.to_thread(_p34_blocked_invoice, db, invoice):
            await call.answer("composite_unsupported", show_alert=True)
            return
'''
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
 n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];lines=s.splitlines(keepends=True)
 return ''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:])
def variants(source):
 ref=HELPER+change(source,FUNC,lambda s:once(s,MAINTAIN,GUARD+MAINTAIN));yield 'reference',ref
 def emit(key,fn,mode,reason,func=FUNC):
  text=change(ref,func,fn);assert text!=ref;ast.parse(text);EXPECT[key]=[('card',mode,reason)];return key,text
 bound='selected card admission before global stale expiry';positive='selected card exact owner status response'
 yield emit('omit_binding',lambda s:once(s,GUARD,''),'stock_product',bound)
 yield emit('late',lambda s:once(s,GUARD+MAINTAIN,MAINTAIN+'\n'+GUARD),'stock_product',bound)
 yield emit('reason',lambda s:once(s,'"composite_unsupported"','"unavailable"'),'stock_product','explicit selected card refusal to owner')
 yield emit('no_alert',lambda s:once(s,'"composite_unsupported", show_alert=True','"composite_unsupported", show_alert=False'),'stock_product','explicit selected card refusal to owner')
 yield emit('strict',lambda s:once(s,'if await asyncio.to_thread(_p34_blocked_invoice, db, invoice):','if True:'),'stock_pending','selected card exact invoice amount status and eligible sibling flags retained')
 for key,a,b,mode in [
  ('stock_omitted','rows.append(db.get_product(order["product_id"]))','rows.append(None)','stock_product'),
  ('custom_target_omitted','                rows.append(target)\n','                rows.append(None)\n','custom_target'),
  ('custom_product_omitted','rows.append(db.get_custom_config_product(target["product_id"]))','rows.append(None)','custom_product'),
  ('pool_target_omitted','                    rows.append(target)\n','                    rows.append(None)\n','pool_target'),
  ('pool_product_omitted','rows.append(db.get_product(target["product_id"]))','rows.append(None)','pool_product'),
  ('request_omitted','            rows.append(request)\n','            rows.append(None)\n','request_target'),
  ('request_product_omitted','rows.append(db.get_product(request["supply_product_id"]))','rows.append(None)','request_product'),
  ('stock_wrong_namespace','db.get_product(order["product_id"])','db.get_custom_config_product(order["product_id"])','stock_product'),
  ('custom_product_wrong_namespace','db.get_custom_config_product(target["product_id"])','db.get_product(target["product_id"])','custom_product'),
  ('pool_product_wrong_namespace','db.get_product(target["product_id"])','db.get_custom_config_product(target["product_id"])','pool_product'),
  ('custom_target_wrong_namespace','db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])','db.get_config_by_id(order["renewal_target_id"])','custom_target'),
  ('pool_target_wrong_namespace','db.get_config_by_id(order["renewal_target_id"])','(lambda t: dict(t, assigned_user_id=t["user_id"]) if t is not None else None)(db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"]))','pool_target'),
  ('request_order_namespace','request = db.get_reseller_request(invoice["ref_id"])','request = (lambda r: dict(r, supply_model="fixed_product", supply_product_id=r["product_id"]) if r is not None else None)(db.get_order(invoice["ref_id"]))','request_product'),
  ('custom_target_wrong_id','db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])','db.get_custom_config_owned(order["renewal_target_id"]+1, invoice["user_id"])','custom_target'),
  ('pool_target_wrong_id','db.get_config_by_id(order["renewal_target_id"])','db.get_config_by_id(order["renewal_target_id"]+1)','pool_target'),
  ('request_wrong_id','db.get_reseller_request(invoice["ref_id"])','db.get_reseller_request(invoice["ref_id"]+1)','request_product')]:
  # Full-line anchors distinguish nested custom and pool append indentation.
  if key=='custom_target_omitted':a='                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])\n'+a;b='                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])\n'+b
  yield emit(key,lambda s,a=a,b=b:once(s,a,b),mode,bound,'_p34_blocked_invoice')
 yield emit('wallet_kind_collision',lambda s:once(s,'if invoice["kind"] == "order":','if invoice["kind"] in ("order", "wallet_topup"):'),'wallet_collision','selected card exact invoice amount status and eligible sibling flags retained','_p34_blocked_invoice')
 yield emit('unrelated_order',lambda s:once(s,'elif invoice["kind"] == "reseller_request":','elif invoice["kind"] == "reseller_request":\n        if composite(db.get_order(invoice["ref_id"])): return True'),'unrelated_order','selected card exact invoice amount status and eligible sibling flags retained','_p34_blocked_invoice')
 yield emit('unrelated_request',lambda s:once(s,'return any(composite(row) for row in rows)','return any(composite(row) for row in rows) or composite(db.get_reseller_request(invoice["ref_id"]+1))'),'unrelated_request','selected card exact invoice amount status and eligible sibling flags retained','_p34_blocked_invoice')
 yield emit('nonfixed_strict',lambda s:once(s,' and request["supply_model"] == "fixed_product"',''),'nonfixed','selected card exact invoice amount status and eligible sibling flags retained','_p34_blocked_invoice')
 yield emit('wrong_invoice_for_predicate',lambda s:once(s,'_p34_blocked_invoice, db, invoice','_p34_blocked_invoice, db, db.get_card_to_card_invoice(invoice["id"]-1)'),'stock_product',bound)
 yield emit('wrong_reference_namespace',lambda s:s.replace('invoice["ref_id"]','invoice["id"]'),'stock_product',bound,'_p34_blocked_invoice')
 yield emit('foreign_disclosure',lambda s:once(s,'invoice["user_id"] != call.from_user.id','False'),'foreign','foreign selected card opaque refusal')
 yield emit('no_expiry',lambda s:once(s,MAINTAIN,'        pass'),'stock_stale','selected card exact invoice amount status and eligible sibling flags retained')
 refresh='        invoice = (await asyncio.to_thread(db.get_card_to_card_invoice, invoice_id))\n        if invoice["status"]'
 yield emit('no_reread',lambda s:once(s,refresh,'        if invoice["status"]'),'stock_stale','selected card re-read SAME invoice payload id after expiry')
 yield emit('wrong_reread',lambda s:once(s,refresh,refresh.replace('invoice_id))','invoice_id-1))')),'stock_pending','selected card re-read SAME invoice payload id after expiry')
 # Same number of calls, wrong ordering: status published before maintenance then
 # maintenance/re-read still performed after it.
 def early_publish(s):
  s=once(s,MAINTAIN+'\n','');line='        invoice = (await asyncio.to_thread(db.get_card_to_card_invoice, invoice_id))\n';assert s.count(line)==2
  pos=s.index(line,s.index(line)+len(line));s=s[:pos]+s[pos+len(line):]
  return s+'\n'+MAINTAIN+'\n'+line
 yield emit('publish_before_expiry_reread',early_publish,'stock_pending','selected card expiry and selected re-read before positive publication')
 for key,a,b,mode in [
  ('completed_result','invoice["status"] == "completed"','invoice["status"] == "wrong"','stock_completed'),
  ('review_result','invoice["status"] == "manual_review"','invoice["status"] == "wrong"','stock_review'),
  ('pending_result','⏳ هنوز پیامک بانک برای این مبلغ دریافت نشده. کمی صبر کن.','wrong pending result','stock_pending')]:yield emit(key,lambda s,a=a,b=b:once(s,a,b),mode,positive)
 yield emit('positive_alert',lambda s:s.replace('show_alert=True','show_alert=False'),'stock_pending',positive)
 yield emit('positive_recipient',lambda s:once(s,'        if invoice["status"] == "completed":','        call.from_user = type(call.from_user)(id=call.from_user.id+1, first_name="wrong")\n        if invoice["status"] == "completed":'),'stock_pending',positive)
 yield emit('invoice_amount',lambda s:once(s,MAINTAIN,MAINTAIN+'\n        with db._get_conn() as conn: conn.execute("UPDATE card_to_card_invoices SET amount_toman=999 WHERE id=?", (invoice_id,))'),'stock_pending','selected card exact invoice amount status and eligible sibling flags retained')
