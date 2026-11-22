"""P02 independent actual route admission and effect mutations, scratch only."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ku-kv/variants.py'
s=importlib.util.spec_from_file_location('p04',p);p04=importlib.util.module_from_spec(s);s.loader.exec_module(p04)
edit=p04.edit
SOURCES=['admin_panel/server.py']
GUARD=p04.WEB_GUARD
FUNCTIONS=[('C03','api_quote_reseller_request','quote_reseller_request','quote'),('C16reject','api_reject_reseller_request','reject_reseller_request','reject'),('C16cancel','api_cancel_reseller_request','admin_cancel_reseller_request','cancel')]
def variants(web):
    ref=web
    for prefix,fn,call,action in FUNCTIONS:
        anchor=('    try:\n        await asyncio.to_thread(db.quote_reseller_request,' if action=='quote' else '    (await asyncio.to_thread(db.'+call+',')
        ref=edit(ref,fn,anchor,GUARD+anchor)
    yield 'reference',ref
    for prefix,fn,call,action in FUNCTIONS:
        def v(name,old,new):return prefix+'_'+name,edit(ref,fn,old,new)
        yield v('omit',GUARD,'')
        x=edit(ref,fn,GUARD,'');anchor='    (await asyncio.to_thread(db.log_admin_action, \n'
        yield prefix+'_late',edit(x,fn,anchor,GUARD+anchor)
        yield v('reason',"'composite_unsupported'","'unsupported'")
        cond="_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
        for m in ['legacy','missing','unrelated','nonfixed']:
            pred=("'service_kind' not in _product.keys()" if m=='missing' else "'service_kind' in _product.keys() and _product['service_kind'] == 'legacy'")
            new="_product and (("+pred+") or ('service_kind' in _product.keys() and _product['service_kind'] == 'composite'))"
            if m=='unrelated':new='any("service_kind" in _r.keys() and _r["service_kind"] == "composite" for _r in (db.get_product(_p["id"]) for _p in db.get_all_products())) or ('+cond+')'
            if m=='nonfixed':yield v('strict_nonfixed',GUARD,'    if req["supply_model"] != "fixed_product":\n        raise HTTPException(403,"composite_unsupported")\n'+GUARD)
            else:yield v('strict_'+m,cond,new)
        yield v('target','db.'+call+', request_id,','db.'+call+', 2,')
        if action=='quote':
            yield v('price','db.quote_reseller_request, request_id, body.price_toman,','db.quote_reseller_request, request_id, 12001,')
            yield v('panel','body.price_toman, body.panel_server_id,','body.price_toman, None,')
            yield v('actor','body.panel_server_id, admin["id"],','body.panel_server_id, 1,')
            yield v('methods','body.discount_percent, payment_methods)','body.discount_percent, ["wallet"])')
            yield v('callback','f"resreq_pay:{request_id}"','f"resreq_pay:2"')
            yield v('recipient','_bot_token(), req["user_id"],','_bot_token(), 6102,')
        elif action=='reject':
            yield v('status','db.reject_reseller_request, request_id, body.kind,','db.reject_reseller_request, request_id, "payment_rejected",')
            yield v('actor','body.kind, admin["id"], reason','body.kind, 1, reason')
            yield v('reject_reason','admin["id"], reason))','admin["id"], "wrong reason"))')
            yield v('recipient','await notify_user(req["user_id"],','await notify_user(6102,')
        else:
            yield v('actor','db.admin_cancel_reseller_request, request_id, admin["id"]','db.admin_cancel_reseller_request, request_id, 1')
            fsm='        _set_main_bot_fsm_state(req["user_id"], None, {})\n'
            yield v('fsm_owner',fsm,fsm.replace('req["user_id"]','6102'))
            yield v('fsm_state',fsm,fsm.replace('None, {}','"preserved", {}'))
            yield v('fsm_data',fsm,fsm.replace('None, {}','None, {"keep":7}'))
            yield v('recipient','await notify_user(req["user_id"],','await notify_user(6102,')
            # Real SQL cancellation must precede affected requester FSM clearing.
            cancel='    (await asyncio.to_thread(db.admin_cancel_reseller_request, request_id, admin["id"]))\n'
            x=edit(ref,fn,cancel,'');anchor='        _set_main_bot_fsm_state(req["user_id"], None, {})\n'
            yield prefix+'_fsm_before_cancel',edit(x,fn,anchor,anchor+'    '+cancel)
        # Audit actor/action/detail independently differ from persisted reviewer.
        action_name={'quote':'reseller_request_quote','reject':'reseller_request_reject','cancel':'reseller_request_admin_cancel'}[action]
        auditactor='        admin["id"], "'+action_name+'",'
        yield v('audit_actor',auditactor,auditactor.replace('admin["id"]','1'))
        yield v('audit_action','"'+action_name+'"','"wrong_action"')
        yield v('audit_request','f"درخواست #{request_id} | کاربر','f"درخواست #999 | کاربر')
        start=ref.index('    (await asyncio.to_thread(db.log_admin_action, ',ref.index('async def '+fn));end=ref.index('    ))',start)+len('    ))\n');audit=ref[start:end]
        x=edit(ref,fn,audit,'')
        anchor=('    try:\n        await asyncio.to_thread(db.quote_reseller_request,' if action=='quote' else '    (await asyncio.to_thread(db.'+call+',')
        yield prefix+'_audit_before_persistence',edit(x,fn,anchor,audit+anchor)
        # Emit actual notification before audit; same actual SQL remains.
        anchor='    return {"ok": True}\n'
        yield prefix+'_notice_before_audit',edit(x,fn,anchor,audit+anchor)
        if action=='cancel':
            x=edit(ref,fn,'    if req["status"] == "awaiting_bot_info":\n'+fsm,'')
            yield prefix+'_audit_before_fsm',edit(x,fn,audit,audit+fsm[4:])
