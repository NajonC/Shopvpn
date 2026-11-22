"""P03 scratch-only callers, accepted P04 dependency admission unchanged."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ku-kv/variants.py'
s=importlib.util.spec_from_file_location('p04',p);p04=importlib.util.module_from_spec(s);s.loader.exec_module(p04)
edit=p04.edit
SOURCES=['admin_panel/server.py','handlers_admin.py']
WEB='api_approve_reseller_request_payment';TG='cb_resreq_payok'
WG=p04.WEB_GUARD
TG_G='''            if req["supply_model"] == "fixed_product" and req["supply_product_id"]:
                _product = db.get_product(req["supply_product_id"])
                if _product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite':
                    await call.answer('composite_unsupported', show_alert=True)
                    return
'''

def variants(web,tg):
    refs=[edit(web,p04.WEB,'    owner_id = req["user_id"]\n',p04.WEB_GUARD+'    owner_id = req["user_id"]\n'),edit(tg,p04.TG,'            owner_id = req["user_id"]\n',p04.TG_GUARD+'            owner_id = req["user_id"]\n')]
    for i,(fn,g,indent) in enumerate([(WEB,WG,'    '),(TG,TG_G,'            ')]):
        anchor=indent+'if not (await asyncio.to_thread(db.approve_reseller_request_payment, request_id, '+('admin["id"]' if i==0 else 'call.from_user.id')+')):\n'
        refs[i]=edit(refs[i],fn,anchor,g+anchor)
    yield 'reference',*refs
    for i,(fn,g,indent,prefix) in enumerate([(WEB,WG,'    ','C04'),(TG,TG_G,'            ','C08')]):
        def v(name,old,new):
            x=refs.copy();x[i]=edit(x[i],fn,old,new);return prefix+'_'+name,*x
        yield v('omit',g,'')
        x=edit(refs[i],fn,g,'');anchor=indent+'(await asyncio.to_thread(db.log_admin_action, \n'
        y=refs.copy();y[i]=edit(x,fn,anchor,g+anchor);yield prefix+'_late',*y
        yield v('reason',"'composite_unsupported'","'unsupported'")
        cond="_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
        for m in ['legacy','missing','unrelated']:
            pred=("'service_kind' not in _product.keys()" if m=='missing' else "'service_kind' in _product.keys() and _product['service_kind'] == 'legacy'")
            new="_product and (("+pred+") or ('service_kind' in _product.keys() and _product['service_kind'] == 'composite'))"
            if m=='unrelated':new='any("service_kind" in _r.keys() and _r["service_kind"] == "composite" for _r in (db.get_product(_p["id"]) for _p in db.get_all_products())) or ('+cond+')'
            yield v('strict_'+m,cond,new)
        claim='db.approve_reseller_request_payment, request_id, '+('admin["id"]' if i==0 else 'call.from_user.id')
        yield v('claim_target',claim,claim.replace('request_id','2'))
        yield v('claim_actor',claim,claim.rsplit(', ',1)[0]+', 1')
        # Target another valid awaiting request, not a masked invalid-status setup.
        audit_actor=indent+'    '+('admin["id"]' if i==0 else 'call.from_user.id')+', "reseller_request_payment_approve",'
        yield v('audit_actor',audit_actor,audit_actor.replace('admin["id"]' if i==0 else 'call.from_user.id','1'))
        yield v('audit_action','"reseller_request_payment_approve"','"wrong_action"')
        yield v('audit_request','f"درخواست #{request_id} | کاربر','f"درخواست #999 | کاربر')
        if i==0:
            fsm='        _set_main_bot_fsm_state(req["user_id"], "ResellerRequestFlow:waiting_bot_token", {"resreq_request_id": request_id})\n'
            yield v('fsm_owner',fsm,fsm.replace('req["user_id"]','6102'))
            yield v('fsm_request',fsm,fsm.replace(': request_id',': 2'))
            yield v('fsm_state',fsm,fsm.replace('waiting_bot_token','waiting_owner_id'))
            yield v('recipient','await notify_user(\n            req["user_id"],','await notify_user(\n            6102,')
            anchor='        await notify_user(\n'
            # Move FSM after complete notify block, valid executable reorder.
            start=refs[i].index(anchor,refs[i].index('async def '+fn));end=refs[i].index('\n        )',start)+len('\n        )\n');notice=refs[i][start:end]
            x=edit(refs[i],fn,fsm,'');y=refs.copy();y[i]=edit(x,fn,notice,notice+fsm);yield prefix+'_notice_before_fsm',*y
            yield v('primary_only','            _admission_ids += [int(_item["product_id"]) for _item in _raw_items]\n','')
        else:
            yield v('fsm_owner','chat_id=req["user_id"], user_id=req["user_id"]','chat_id=6102, user_id=6102')
            yield v('fsm_request','await user_state.update_data(resreq_request_id=request_id)','await user_state.update_data(resreq_request_id=2)')
            yield v('fsm_state','await user_state.set_state(ResellerRequestFlow.waiting_bot_token)','await user_state.set_state(ResellerRequestFlow.waiting_owner_id)')
            yield v('recipient','await bot.send_message(\n                        req["user_id"],','await bot.send_message(\n                        6102,')

        # Each caller's attributed audit must follow its own real SQL claim.
        start=refs[i].index(indent+'(await asyncio.to_thread(db.log_admin_action, ',refs[i].index('async def '+fn))
        end=refs[i].index(indent+'))',start)+len(indent+'))\n')
        audit=refs[i][start:end]
        x=edit(refs[i],fn,audit,'')
        claimline=indent+'if not (await asyncio.to_thread(db.approve_reseller_request_payment, request_id, '+('admin["id"]' if i==0 else 'call.from_user.id')+')):\n'
        y=refs.copy();y[i]=edit(x,fn,claimline,audit+claimline);yield prefix+'_audit_before_claim',*y
        # Move audit after fulfillment, preserving real downstream calls and SQL.
        anchor=(indent+'return {"ok": True}\n' if i==0 else indent+'try:\n                await call.message.edit_caption(caption=(call.message.caption or "") + "\\n\\n✅ پرداخت تایید شد.")')
        if i==0:
            # There are two returns; choose finalizer call as the unique tail anchor.
            anchor='        await _finalize_no_bot_reseller_request_web(req, request)\n'
            moved=''.join('    '+line if line.strip() else line for line in audit.splitlines(True))
            y=refs.copy();y[i]=edit(x,fn,anchor,anchor+moved);yield prefix+'_finalizer_before_audit',*y
        else:
            anchor='                await _finalize_no_bot_reseller_request(req, bot)\n'
            moved=''.join('    '+line if line.strip() else line for line in audit.splitlines(True))
            y=refs.copy();y[i]=edit(x,fn,anchor,anchor+moved);yield prefix+'_finalizer_before_audit',*y
            state='                await user_state.set_state(ResellerRequestFlow.waiting_bot_token)\n                await user_state.update_data(resreq_request_id=request_id)\n'
            # Put state after the send (outside try), still before final caption.
            x=edit(refs[i],fn,state,'')
            anchor='            else:\n                # «لینک اختصاصی داخل بات اصلی»'
            y=refs.copy();y[i]=edit(x,fn,anchor,state+anchor);yield prefix+'_notice_before_fsm',*y
