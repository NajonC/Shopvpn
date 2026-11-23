"""C15 minimal source-only caller admissions and independently applied mutations."""
import ast
SOURCES=['handlers_admin.py']
def edit(s,fn,old,new):
 n=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(n)==1
 n=n[0];lines=s.splitlines(True);body=''.join(lines[n.lineno-1:n.end_lineno]);assert body.count(old)==1,(fn,old,body.count(old))
 return ''.join(lines[:n.lineno-1])+body.replace(old,new,1)+''.join(lines[n.end_lineno:])
COND="_product and (_product['service_kind'] if 'service_kind' in _product.keys() else None) == 'composite'"
FUN=[('reject','cb_resreq_reject','call','            await state.update_data(resreq_reject_id=request_id, resreq_reject_status="rejected")\n'),('payreject','cb_resreq_payreject','call','            await state.update_data(resreq_reject_id=request_id, resreq_reject_status="payment_rejected")\n'),('reason','process_resreq_reject_reason','message','            await state.clear()\n'),('cancel','cb_resreq_admin_cancel','call','            (await asyncio.to_thread(db.admin_cancel_reseller_request, request_id, call.from_user.id))\n')]
def guard(target):
 return '''            if req and req["supply_model"] == "fixed_product" and req["supply_product_id"]:
                _product = db.get_product(req["supply_product_id"])
                if '''+COND+''':
                    await '''+target+'''.answer('composite_unsupported' '''+(', show_alert=True' if target=='call' else '')+''')
                    return
'''
def variants(source):
 ref=source
 for entry,fn,target,anchor in FUN:ref=edit(ref,fn,anchor,guard(target)+anchor)
 yield 'reference',ref
 for entry,fn,target,anchor in FUN:
  g=guard(target)
  def v(name,old,new):return entry+'_'+name,edit(ref,fn,old,new)
  yield v('omit',g,'')
  yield entry+'_late',edit(edit(ref,fn,g,''),fn,anchor,anchor+g)
  yield v('reason',"'composite_unsupported'","'unsupported'")
  for marker in ['legacy','missing','unrelated']:
   predicate="'service_kind' not in _product.keys()" if marker=='missing' else "(_product['service_kind'] if 'service_kind' in _product.keys() else None) == 'legacy'"
   if marker=='unrelated':predicate="any((db.get_product(p['id'])['service_kind'] if 'service_kind' in db.get_product(p['id']).keys() else None) == 'composite' for p in db.get_all_products())"
   yield v('strict_'+marker,COND,'('+COND+') or ('+predicate+')')
 for name,fn,old,new in [
 ('reject_id','cb_resreq_reject','resreq_reject_id=request_id','resreq_reject_id=999'),
 ('reject_status','cb_resreq_reject','resreq_reject_status="rejected"','resreq_reject_status="payment_rejected"'),
 ('payreject_id','cb_resreq_payreject','resreq_reject_id=request_id','resreq_reject_id=999'),
 ('payreject_status','cb_resreq_payreject','resreq_reject_status="payment_rejected"','resreq_reject_status="rejected"'),
 ('reason_target','process_resreq_reject_reason','db.reject_reseller_request, request_id, status,','db.reject_reseller_request, 999, status,'),
 ('reason_status','process_resreq_reject_reason','db.reject_reseller_request, request_id, status,','db.reject_reseller_request, request_id, "rejected",'),
 ('reason_actor','process_resreq_reject_reason','status, message.from_user.id, reason','status, 6102, reason'),
 ('reason_value','process_resreq_reject_reason','message.from_user.id, reason','message.from_user.id, "wrong"'),
 ('reason_clear','process_resreq_reject_reason','            await state.clear()\n',''),
 ('reason_recipient','process_resreq_reject_reason','                    req["user_id"],','                    6102,'),
 ('cancel_target','cb_resreq_admin_cancel','db.admin_cancel_reseller_request, request_id,','db.admin_cancel_reseller_request, 999,'),
 ('cancel_actor','cb_resreq_admin_cancel','request_id, call.from_user.id','request_id, 6102'),
 ('cancel_clear','cb_resreq_admin_cancel','                    await user_state.clear()','                    pass'),
 ('cancel_recipient','cb_resreq_admin_cancel','                    req["user_id"],','                    6102,'),
 ('cancel_fsm_owner','cb_resreq_admin_cancel','chat_id=req["user_id"], user_id=req["user_id"]','chat_id=6102, user_id=6102'),
 ]:yield name,edit(ref,fn,old,new)
 for entry,fn,target,anchor in FUN:
  if entry in ('reject','payreject'):
   line='            await state.set_state(AdminResellerRequestFlow.waiting_reject_reason)\n'
   prompt='            await call.message.answer("دلیل رد '+('درخواست' if entry=='reject' else 'پرداخت')+' را بنویسید (برای کاربر ارسال می‌شود):")\n'
   yield entry+'_prompt_before_state',edit(edit(ref,fn,line,''),fn,prompt,prompt+line)
  elif entry=='reason':
   line='            (await asyncio.to_thread(db.reject_reseller_request, request_id, status, message.from_user.id, reason))\n'
   anchor2='            await message.answer("✅ ثبت شد و به کاربر اطلاع داده شد.")\n'
   yield 'reason_notice_before_sql',edit(edit(ref,fn,line,''),fn,anchor2,anchor2+line)
  else:
   yield 'cancel_notice_before_sql',edit(edit(ref,fn,anchor,''),fn,'            requests = (await asyncio.to_thread(db.list_open_reseller_requests))\n',anchor+'            requests = (await asyncio.to_thread(db.list_open_reseller_requests))\n')
 # Each publication/audit and each stated order edge has its own observable mutation.
 for entry,fn in [('reason','process_resreq_reject_reason'),('cancel','cb_resreq_admin_cancel')]:
  yield entry+'_audit_actor',edit(ref,fn,'                '+('message' if entry=='reason' else 'call')+'.from_user.id, "reseller_request_', '                6102, "reseller_request_')
  yield entry+'_audit_action',edit(ref,fn,'"reseller_request_'+('reject' if entry=='reason' else 'admin_cancel')+'"','"wrong_action"')
  yield entry+'_menu_omit',edit(ref,fn,'                await _notify_user_inline_menu(bot, req["user_id"])\n','')
  if entry=='reason':
   yield 'reason_publication_value',edit(ref,fn,'f"❌ متاسفانه {label} شما (#{request_id}) رد شد.\\n\\nدلیل: {reason}"','f"❌ متاسفانه {label} شما (#{request_id}) رد شد.\\n\\nدلیل: wrong"')
   sql='            (await asyncio.to_thread(db.reject_reseller_request, request_id, status, message.from_user.id, reason))\n'
   yield 'reason_sql_before_clear',edit(edit(ref,fn,sql,''),fn,'            await state.clear()\n',sql+'            await state.clear()\n')
  else:
   yield 'cancel_list_omission',edit(ref,fn,'reply_markup=kb.reseller_requests_open_kb(requests)','reply_markup=kb.reseller_requests_open_kb([])')
   clear='''            if req["status"] == "awaiting_bot_info":
                # کاربر منتظر ارسال توکن بات بوده؛ چون کنسل شد، نباید در این state گیر بماند
                try:
                    user_state = FSMContext(
                        storage=dispatcher.storage,
                        key=StorageKey(bot_id=bot.id, chat_id=req["user_id"], user_id=req["user_id"]),
                    )
                    await user_state.clear()
                except Exception:
                    pass
'''
   anchor='            try:\n                await bot.send_message(\n'
   yield 'cancel_audit_before_clear',edit(edit(ref,fn,clear,''),fn,anchor,clear+anchor)

 # Representation regression probes, never behavioral kills.
 for entry,fn,target,anchor in FUN:
  yield 'row_regression_'+entry,edit(ref,fn,COND,"_product and _product.get('service_kind') == 'composite'")
