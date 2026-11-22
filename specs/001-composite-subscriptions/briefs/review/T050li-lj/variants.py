"""C10/C11 independent admission variants, accepted actual C12 as dependency."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050lg-lh-P08/variants.py'
s=importlib.util.spec_from_file_location('p08',p);p08=importlib.util.module_from_spec(s);s.loader.exec_module(p08)
edit=p08.edit
SOURCES=['handlers_user.py','database.py']
COND="_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
FUN=[('continue','reseller_request_continue','call','        await state.set_state(ResellerRequestFlow.waiting_bot_token)\n'),
 ('token','reseller_request_bot_token','message','        temp_bot = Bot(token=token)\n'),
 ('owner','reseller_request_owner_id','message','        (await asyncio.to_thread(\n            db.set_reseller_request_status, request_id, "awaiting_bot_info", owner_telegram_id=owner_id\n        ))\n'),
 ('selfok','reseller_request_owner_id_confirmed','call','        await call.answer()\n'),
 ('externalok','reseller_request_owner_confirm_external','call','        await call.answer()\n'),
 ('externalno','reseller_request_owner_reject_external','call','        await call.answer()\n')]
PRELUDE='''        _data = await state.get_data()
        _req = await asyncio.to_thread(db.get_reseller_request, _data.get("resreq_request_id"))
'''
def guard(target,req='req'):
 return f'''        if {req}["supply_model"] == "fixed_product" and {req}["supply_product_id"]:
            _product = db.get_product({req}["supply_product_id"])
            if '''+COND+f''':
                await {target}.answer('composite_unsupported' '''+(', show_alert=True' if target=='call' else '')+''')
                return
'''

def variants(source,database):
 ref=next(p08.variants(source,database))[1]
 for entry,fn,target,anchor in FUN:
  ref=edit(ref,fn,anchor,(PRELUDE if entry=='token' else '')+guard(target,'_req' if entry=='token' else 'req')+anchor)
 yield 'reference',ref,database
 for entry,fn,target,anchor in FUN:
  g=guard(target,'_req' if entry=='token' else 'req')
  def v(name,old,new):return entry+'_'+name,edit(ref,fn,old,new),database
  yield v('omit',g,'')
  x=edit(ref,fn,g,'')
  if entry=='continue':lateanchor=anchor
  elif entry=='token':lateanchor='        await temp_bot.session.close()\n        if (await asyncio.to_thread(db.get_reseller_bot_by_token, token)):'
  elif entry=='owner':lateanchor=anchor
  elif entry=='selfok':lateanchor='        await state.clear()\n        await _finalize_dedicated_bot_reseller(req, bot, dispatcher)\n'
  elif entry=='externalok':lateanchor='        except Exception:\n            pass\n'
  else:lateanchor='        (await asyncio.to_thread(\n            db.set_reseller_request_status, request_id, "awaiting_bot_info", owner_telegram_id=None\n        ))\n'
  if entry=='token':replacement='        await temp_bot.session.close()\n'+g+'        if (await asyncio.to_thread(db.get_reseller_bot_by_token, token)):'
  elif entry=='selfok':replacement='        await state.clear()\n'+g+'        await _finalize_dedicated_bot_reseller(req, bot, dispatcher)\n'
  else:replacement=lateanchor+g
  yield entry+'_late',edit(x,fn,lateanchor,replacement),database
  yield v('reason',"'composite_unsupported'","'unsupported'")
  for marker in ['legacy','missing','unrelated']:
   pred="'service_kind' not in _product.keys()" if marker=='missing' else "_product.get('service_kind') == 'legacy'"
   new='_product and (('+pred+") or _product.get('service_kind') == 'composite')"
   if marker=='unrelated':new='any(db.get_product(p["id"]).get("service_kind") == "composite" for p in db.get_all_products()) or ('+COND+')'
   yield v('strict_'+marker,COND,new)
 for name,fn,old,new in [
  ('continue_request','reseller_request_continue','state.update_data(resreq_request_id=request_id)','state.update_data(resreq_request_id=999)'),
  ('continue_state','reseller_request_continue','state.set_state(ResellerRequestFlow.waiting_bot_token)','state.set_state(ResellerRequestFlow.waiting_owner_id)'),
  ('continue_prompt','reseller_request_continue','🤖 توکن بات نمایندگی خودتان را از @BotFather ارسال کنید:','wrong prompt'),
  ('token_username','reseller_request_bot_token','request_id, token, me.username','request_id, token, "wrong_username"'),
  ('token_value','reseller_request_bot_token','request_id, token, me.username','request_id, token + "x", me.username'),
  ('token_target','reseller_request_bot_token','db.set_reseller_request_bot, request_id,','db.set_reseller_request_bot, 999,'),
  ('token_fsm','reseller_request_bot_token','resreq_bot_username=me.username','resreq_bot_username="wrong_username"'),
  ('token_state','reseller_request_bot_token','state.set_state(ResellerRequestFlow.waiting_owner_id)','state.set_state(ResellerRequestFlow.waiting_bot_token)'),
  ('token_prompt','reseller_request_bot_token','f"✅ توکن معتبر است: @{me.username}','f"✅ توکن معتبر است: @wrong_username'),
  ('owner_value','reseller_request_owner_id','owner_telegram_id=owner_id','owner_telegram_id=9001'),
  ('owner_target','reseller_request_owner_id','request_id, "awaiting_bot_info", owner_telegram_id=owner_id','999, "awaiting_bot_info", owner_telegram_id=owner_id'),
  ('owner_fsm','reseller_request_owner_id','resreq_owner_id=owner_id','resreq_owner_id=9001'),
  ('owner_state','reseller_request_owner_id','state.set_state(ResellerRequestFlow.waiting_owner_id_confirm)','state.set_state(ResellerRequestFlow.waiting_owner_id)'),
  ('owner_recipient','reseller_request_owner_id','                owner_id,\n','                9001,\n'),
  ('owner_self_callback','reseller_request_owner_id','kb.reseller_owner_id_confirm_kb()','kb.reseller_request_owner_wait_kb(999)'),
  ('owner_prompt','reseller_request_owner_id','f"آیدی عددی وارد‌شده: `{owner_id}`','f"آیدی عددی وارد‌شده: `9001`'),
  ('owner_callback','reseller_request_owner_id','kb.reseller_owner_external_confirm_kb(request_id)','kb.reseller_owner_external_confirm_kb(999)'),
  ('selfok_no_clear','reseller_request_owner_id_confirmed','        await state.clear()\n        await _finalize','        await _finalize'),
  ('externalok_no_markup','reseller_request_owner_confirm_external','            await call.message.edit_reply_markup(reply_markup=None)','            pass'),
  ('externalno_owner','reseller_request_owner_reject_external','owner_telegram_id=None','owner_telegram_id=9001'),
  ('externalno_request','reseller_request_owner_reject_external','db.set_reseller_request_status, request_id,','db.set_reseller_request_status, 999,'),
  ('externalno_state','reseller_request_owner_reject_external','user_state.set_state(ResellerRequestFlow.waiting_owner_id)','user_state.set_state(ResellerRequestFlow.waiting_bot_token)'),
  ('externalno_recipient','reseller_request_owner_reject_external','                req["user_id"],','                9001,'),
 ]:yield name,edit(ref,fn,old,new),database
 # Actual operation ordering, preserving necessary variables/preconditions.
 fn='reseller_request_continue';line='        await state.set_state(ResellerRequestFlow.waiting_bot_token)\n';x=edit(ref,fn,line,'')
 anchor='        await call.message.answer("🤖 توکن بات نمایندگی خودتان را از @BotFather ارسال کنید:")\n'
 yield 'continue_prompt_before_state',edit(x,fn,anchor,anchor+line),database
 fn='reseller_request_bot_token';line='            (await asyncio.to_thread(db.set_reseller_request_bot, request_id, token, me.username))\n'
 x=edit(ref,fn,line,'            pass\n')
 anchor='        await state.update_data(resreq_bot_token=token, resreq_bot_username=me.username)\n'
 yield 'token_fsm_before_write',edit(x,fn,anchor,anchor+'        if request_id:\n'+line),database
 fn='reseller_request_owner_id';line='        (await asyncio.to_thread(\n            db.set_reseller_request_status, request_id, "awaiting_bot_info", owner_telegram_id=owner_id\n        ))\n'
 x=edit(ref,fn,line,'')
 anchor='        if sent_ok:\n';yield 'owner_notice_before_write',edit(x,fn,anchor,line+anchor),database
 fn='reseller_request_owner_reject_external';line='        (await asyncio.to_thread(\n            db.set_reseller_request_status, request_id, "awaiting_bot_info", owner_telegram_id=None\n        ))\n'
 x=edit(ref,fn,line,'');anchor='        await _safe_edit(call.message, "❌ درخواست مالکیت این نمایندگی را رد کردید.")\n'
 yield 'externalno_edit_before_write',edit(x,fn,anchor,anchor+line),database
