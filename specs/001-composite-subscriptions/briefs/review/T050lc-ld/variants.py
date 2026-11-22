"""P05 source-only references; independent resumed toggle and confirmation."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ku-kv/variants.py'
s=importlib.util.spec_from_file_location('p04',p);p04=importlib.util.module_from_spec(s);s.loader.exec_module(p04)
edit=p04.edit
SOURCES=['handlers_admin.py']
COND="_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
def guard(target='call',indent=12):
    t=' '*indent
    return t+'if req["supply_model"] == "fixed_product" and req["supply_product_id"]:\n'+t+'    _product = db.get_product(req["supply_product_id"])\n'+t+'    if '+COND+':\n'+t+f"        await {target}.answer('composite_unsupported'"+(', show_alert=True' if target=='call' else '')+')\n'+t+'        return\n'
G=guard();M=guard('message');T=guard(indent=16)
FUN=[('approve','cb_resreq_approve'),('panel','cb_resreq_panel'),('price','process_resreq_price'),('toggle','cb_resreq_payment_methods'),('confirm','cb_resreq_payment_methods')]
ANCHORS={
'approve':'            if not (await asyncio.to_thread(db.claim_reseller_request, request_id, call.from_user.id)):\n',
'panel':'            await state.update_data(resreq_request_id=request_id, resreq_panel_id=panel_id or None)\n',
'price':'            await state.update_data(resreq_price=price)\n',
'confirm':'            await state.clear()\n'}
RESOLVE='                request_id = data.get("resreq_request_id")\n                req = await asyncio.to_thread(db.get_reseller_request, request_id)\n'
def variants(source):
    ref=source
    for entry,fn in FUN:
        if entry=='toggle':
            anchor='                idx = int(parts[2])\n';ref=edit(ref,fn,anchor,RESOLVE+T+anchor)
        else:ref=edit(ref,fn,ANCHORS[entry],(M if entry=='price' else G)+ANCHORS[entry])
    yield 'reference',ref
    for entry,fn in FUN:
        g=T if entry=='toggle' else M if entry=='price' else G
        # payment-method function has two guards: select the matching branch exactly.
        def change(old,new):
            if entry=='toggle':
                start=ref.index(RESOLVE,ref.index('async def '+fn));end=ref.index('            if parts[1] != "ok":',start)
            elif entry=='confirm':
                start=ref.index('            price = data.get("resreq_price")',ref.index('async def '+fn));end=ref.index('            commission_percent =',start)
            else:return edit(ref,fn,old,new)
            body=ref[start:end];assert body.count(old)==1,(entry,old);return ref[:start]+body.replace(old,new)+ref[end:]
        yield entry+'_omit',change(g,'')
        # Move just after the first actual effect, still before later independent effects.
        late={'approve':'            panels = (await asyncio.to_thread(db.get_panel_servers, active_only=True))\n','panel':'            await state.set_state(AdminResellerRequestFlow.waiting_price)\n','price':'            tier = (await asyncio.to_thread(db.get_reseller_tier, req["tier_code"])) if req["tier_code"] else None\n','toggle':'                    try:\n','confirm':'            if not req or not price or req["status"] != "pending_review":\n'}[entry]
        x=change(g,'')
        yield entry+'_late',edit(x,fn,late,(''.join('    '+line for line in g.splitlines(True)) if entry=='toggle' else g)+late)
        yield entry+'_reason',change("'composite_unsupported'","'unsupported'")
        for marker in ['legacy','missing','unrelated']:
            pred="'service_kind' not in _product.keys()" if marker=='missing' else "_product.get('service_kind') == 'legacy'"
            new='_product and (('+pred+") or _product.get('service_kind') == 'composite')"
            if marker=='unrelated':new='any(db.get_product(p["id"]).get("service_kind") == "composite" for p in db.get_all_products()) or ('+COND+')'
            yield entry+'_strict_'+marker,change(COND,new)
    for name,fn,old,new in [
        ('approve_actor','cb_resreq_approve','db.claim_reseller_request, request_id, call.from_user.id','db.claim_reseller_request, request_id, 6102'),
        ('approve_target','cb_resreq_approve','db.claim_reseller_request, request_id,','db.claim_reseller_request, 2,'),
        ('approve_panel_callback','cb_resreq_approve','kb.reseller_request_panel_pick_kb(request_id, panels)','kb.reseller_request_panel_pick_kb(2, panels)'),
        ('panel_request','cb_resreq_panel','resreq_request_id=request_id','resreq_request_id=2'),
        ('panel_panel','cb_resreq_panel','resreq_panel_id=panel_id or None','resreq_panel_id=None'),
        ('panel_state','cb_resreq_panel','AdminResellerRequestFlow.waiting_price','AdminResellerRequestFlow.waiting_percent'),
        ('price_amount','process_resreq_price','resreq_price=price','resreq_price=12001'),
        ('toggle_selection','cb_resreq_payment_methods','resreq_pm_selected=selected','resreq_pm_selected=["wallet"]'),
        ('confirm_target','cb_resreq_payment_methods','db.quote_reseller_request, request_id,','db.quote_reseller_request, 2,'),
        ('confirm_price','cb_resreq_payment_methods','request_id, price, panel_id, call.from_user.id,','request_id, 12001, panel_id, call.from_user.id,'),
        ('confirm_panel','cb_resreq_payment_methods','request_id, price, panel_id, call.from_user.id,','request_id, price, None, call.from_user.id,'),
        ('confirm_actor','cb_resreq_payment_methods','request_id, price, panel_id, call.from_user.id,','request_id, price, panel_id, 6102,'),
        ('confirm_methods','cb_resreq_payment_methods','discount_percent, selected))','discount_percent, ["wallet"]))'),
        ('confirm_clear','cb_resreq_payment_methods','            await state.clear()\n',''),
        ('confirm_audit_actor','cb_resreq_payment_methods','call.from_user.id, "reseller_request_quote",','6102, "reseller_request_quote",'),
        ('confirm_audit_action','cb_resreq_payment_methods','"reseller_request_quote"','"wrong"'),
        ('confirm_audit_detail','cb_resreq_payment_methods','f"درخواست #{request_id} | کاربر','f"درخواست #999 | کاربر'),
        ('confirm_recipient','cb_resreq_payment_methods','                    req["user_id"],','                    6102,'),
        ('confirm_callback','cb_resreq_payment_methods','kb.reseller_request_pay_kb(request_id)','kb.reseller_request_pay_kb(2)'),
    ]:yield name,edit(ref,fn,old,new)
    # Move state writes after their actual transport effect; observed snapshots must catch it.
    for entry,fn,line,anchor in [
        ('panel','cb_resreq_panel','            await state.set_state(AdminResellerRequestFlow.waiting_price)\n','            await call.answer()\n'),
        ('toggle','cb_resreq_payment_methods','                    await state.update_data(resreq_pm_selected=selected)\n','                    except TelegramBadRequest:\n'),
    ]:
        x=edit(ref,fn,line,'')
        if entry=='toggle':
            anchor='                        await call.message.edit_reply_markup(reply_markup=kb.reseller_request_payment_methods_kb(items, selected))\n'
            yield entry+'_order',edit(x,fn,anchor,anchor+'    '+line)
        else:yield entry+'_order',edit(x,fn,anchor,line+anchor)

    # Own claim must be visible before panel publication.
    fn='cb_resreq_approve'
    begin=ref.index(ANCHORS['approve'],ref.index('async def '+fn));end=ref.index('            panels =',begin)
    block=ref[begin:end];x=edit(ref,fn,block,'')
    yield 'approve_order',edit(x,fn,'            await call.answer()\n',block+'            await call.answer()\n')
    fn='process_resreq_price';line='            await state.update_data(resreq_price=price)\n'
    x=edit(ref,fn,line,'');anchor='            await _resreq_show_payment_methods(message, state, req, price)\n'
    yield 'price_order',edit(x,fn,anchor,anchor+line)
    fn='cb_resreq_payment_methods'
    begin=ref.index('            percent_log =',ref.index('async def '+fn));end=ref.index('            labels =',begin);audit=ref[begin:end]
    x=edit(ref,fn,audit,'');anchor='            (await asyncio.to_thread(db.quote_reseller_request,'
    yield 'confirm_audit_order',edit(x,fn,anchor,audit+anchor)
    # Mutate publication order without removing actual persistence or audit.
    x=edit(ref,fn,audit,'');anchor='        @router.callback_query(F.data.startswith("resreq_reject:"))'
    pos=x.index(anchor,x.index('async def '+fn));x=x[:pos]+audit+x[pos:]
    yield 'confirm_notice_order',x

    fn='cb_resreq_payment_methods';line='            await state.clear()\n'
    x=edit(ref,fn,line,'');anchor='            percent_log ='
    yield 'confirm_clear_order',edit(x,fn,anchor,line+anchor)
