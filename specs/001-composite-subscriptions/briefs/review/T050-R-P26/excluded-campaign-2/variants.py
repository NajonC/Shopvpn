"""R41/R42 typed selectors at each actual caller; actual methods remain intact."""
import ast
SOURCES=['admin_panel/server.py','handlers_admin.py']
EXPECT={}
CALLERS={'approve':(0,'api_approve_order'),'reject':(0,'api_reject_order'),'telegram':(1,'cb_order_reject')}
BODY='''def composite(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
new_product_guard = custom_target_guard = custom_product_guard = pool_target_guard = pool_product_guard = None
if order["is_renewal"] and order["renewal_target_kind"] == "custom":
    custom_target_guard = await asyncio.to_thread(db.get_custom_config_owned, order["renewal_target_id"], order["user_id"])
    if custom_target_guard is not None and custom_target_guard["product_id"] is not None:
        custom_product_guard = await asyncio.to_thread(db.get_custom_config_product, custom_target_guard["product_id"])
elif order["is_renewal"] and order["renewal_target_kind"] == "config":
    pool_target_guard = await asyncio.to_thread(db.get_config_by_id, order["renewal_target_id"])
    if pool_target_guard is not None and pool_target_guard["assigned_user_id"] != order["user_id"]:
        pool_target_guard = None
    if pool_target_guard is not None:
        pool_product_guard = await asyncio.to_thread(db.get_product, pool_target_guard["product_id"])
elif order["is_custom_config"] and order["custom_product_id"] is not None:
    new_product_guard = await asyncio.to_thread(db.get_custom_config_product, order["custom_product_id"])
if composite(new_product_guard) or composite(custom_target_guard) or composite(custom_product_guard) or composite(pool_target_guard) or composite(pool_product_guard):
'''
def gate(caller):
    text=BODY+('    await call.answer("Unsupported composite legacy review", show_alert=True)\n    return\n' if caller=='telegram' else '    raise HTTPException(403, "Unsupported composite legacy review")\n')
    indent='        ' if caller=='telegram' else '    '
    return ''.join(indent+l+'\n' for l in text.splitlines())
def change(s,name,fn):
    n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.AsyncFunctionDef) and n.name==name];lines=s.splitlines(keepends=True)
    return ''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:])
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));result=s.replace(a,b);return result

def variants(web,bot):
    refs=[web,bot]
    for caller,(i,name) in CALLERS.items():
        anchor=('        ' if caller=='telegram' else '    ')+('if order["status"] != "pending":' if caller=='telegram' else 'if not (await asyncio.to_thread(db.'+('claim_order' if caller=='approve' else 'reject_order')+', order_id)):')
        refs[i]=change(refs[i],name,lambda s:once(s,anchor,gate(caller)+anchor))
    yield 'reference',*refs
    def emit(caller,label,fn,case,reason):
        i,name=CALLERS[caller];texts=refs.copy();texts[i]=change(texts[i],name,fn);assert texts!=refs
        for s in texts:ast.parse(s)
        key=caller+'_'+label;EXPECT[key]=[(caller,case,reason)];return key,*texts
    for caller in CALLERS:
        g=gate(caller);indent='        ' if caller=='telegram' else '    '
        for case in ['new_product','custom_target','custom_product','pool_target','pool_product']:
            yield emit(caller,'omit_'+case,lambda s,c=case:once(s,'composite('+c+'_guard)','False'),case,'selected manual review crossed')
        yield emit(caller,'late',lambda s:once(s,g,indent+'await asyncio.to_thread(db.'+('claim_order' if caller=='approve' else 'reject_order')+', order_id)\n'+g),'new_product','selected manual review crossed')
        yield emit(caller,'reason',lambda s:once(s,'Unsupported composite legacy review','Unavailable'),'custom_product','explicit registered selected refusal' if caller=='telegram' else 'explicit authenticated selected refusal')
        yield emit(caller,'strict',lambda s:once(s,'if composite(new_product_guard) or','if True or composite(new_product_guard) or'),'new_legacy','permitted authenticated manual decision' if caller!='telegram' else 'exact selected decision status')
        for case,a,b in [
          ('new_product','db.get_custom_config_product, order["custom_product_id"]','db.get_product, order["custom_product_id"]'),
          ('custom_product','db.get_custom_config_product, custom_target_guard["product_id"]','db.get_product, custom_target_guard["product_id"]'),
          ('pool_product','db.get_product, pool_target_guard["product_id"]','db.get_custom_config_product, pool_target_guard["product_id"]'),
          ('custom_target','db.get_custom_config_owned, order["renewal_target_id"], order["user_id"]','db.get_custom_config_owned, order["renewal_target_id"]+1, order["user_id"]'),
          ('pool_target','db.get_config_by_id, order["renewal_target_id"]','db.get_config_by_id, order["renewal_target_id"]+1')]:
            yield emit(caller,'wrong_'+case,lambda s,a=a,b=b:once(s,a,b),case,'selected manual review crossed')
        if caller=='approve':
            for label,a,b,case,reason in [
              ('claim_id','db.claim_order, order_id','db.claim_order, order_id+1','new_absent','equal amount sibling'),
              ('custom_approve_id','db.approve_custom_config_order, order_id','db.approve_custom_config_order, order_id+1','new_absent','equal amount sibling'),
              ('renewal_approve_id','db.approve_renewal_order, order_id','db.approve_renewal_order, order_id+1','custom_legacy','equal amount sibling'),
              ('recipient','await notify_user(order["user_id"], result_text)','await notify_user(order["user_id"]+1, result_text)','custom_legacy','exact selected approval notice'),
              ('audit_actor','admin["id"], "renewal_approve"','2, "renewal_approve"','custom_legacy','exact attributed approval audit'),
              ('skip_renewal','result_text = await execute_renewal(db, order)','result_text = "wrong"','custom_legacy','exact selected approval notice'),
              ('custom_name','username=order["custom_username"]','username="wrong"','new_absent','web exact custom provision arguments')]:
                yield emit(caller,label,lambda s,a=a,b=b:once(s,a,b),case,reason)
        else:
            yield emit(caller,'reject_id',lambda s:once(s,'db.reject_order, order_id','db.reject_order, order_id+1'),'new_absent','equal amount sibling')
            if caller=='reject':
                notice='    await notify_user(order["user_id"], "⛔️ سفارش شما رد شد. در صورت کسر از کیف پول، مبلغ برگشت داده شد.")\n'
                yield emit(caller,'early_notice',lambda s:once(once(s,notice,''),'    if not (await asyncio.to_thread(db.reject_order, order_id)):',notice+'    if not (await asyncio.to_thread(db.reject_order, order_id)):'),'new_absent','reject selected status/refund')
                yield emit(caller,'recipient',lambda s:once(s,'await notify_user(order["user_id"],','await notify_user(order["user_id"]+1,'),'new_absent','web selected notice')
                yield emit(caller,'audit_actor',lambda s:once(s,'admin["id"], "order_reject"','2, "order_reject"'),'new_absent','exact attributed rejection audit')
            else:
                yield emit(caller,'recipient',lambda s:once(s,'                order["user_id"],\n','                order["user_id"]+1,\n'),'new_absent','telegram selected buyer notice')
                yield emit(caller,'audit_actor',lambda s:once(s,'call.from_user.id, "order_reject"','9002, "order_reject"'),'new_absent','exact attributed rejection audit')
                yield emit(caller,'caption',lambda s:once(s,'caption=(call.message.caption or "") + "\\n\\n❌ رد شد."','caption="wrong result"'),'new_absent','telegram exact selected admin result')
    # Shared real refund mechanism: caller observations must detect amount/beneficiary defects.
    # Use caller-local delegation wrappers so each binding is exercised independently.
    for caller in ['reject','telegram']:
        for label,arg in [('refund_amount','order["wallet_used"]+1'),('refund_buyer','order["wallet_used"]')]:
            # An extra refund is a plausible caller bug; assertions observe exact amount and owner.
            uid='order["user_id"]' if label=='refund_amount' else 'order["user_id"]+1'
            text=('        ' if caller=='telegram' else '    ')+f'await asyncio.to_thread(db.add_wallet_credit, {uid}, {arg})\n'
            yield emit(caller,label,lambda s,text=text:once(s,gate(caller),gate(caller)+text),'new_absent','reject selected status/refund' if label=='refund_amount' else 'equal amount sibling')
