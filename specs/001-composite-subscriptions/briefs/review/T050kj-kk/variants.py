"""Scratch-only named legacy continuation isolation, no positive composite workflow."""
from pathlib import Path
import importlib.util
s=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
replace=m.replace
SOURCES=['handlers_user.py']
HELPER="""    def _b67_row(row):
        return row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite'

    def _b67_item(item):
        return item and any(_b67_row(item.get(k)) for k in ['custom', 'config', 'order'])

"""
def variants(source):
 ref=source.replace('    def _find_my_orders_item(',HELPER+'    def _find_my_orders_item(',1)
 entries=[('cb_pay_customgw_renewal','call','        await call.answer()\n'),('receive_customgw_phone_renewal','message','        await state.set_state(RenewalFlow.waiting_receipt)'),('receive_renewal_receipt','message','        file_id, receipt_type = _receipt_payload(message)')]
 guards={}
 for fn,actor,anchor in entries:
  g="        target_cb = ('x' if order['renewal_target_kind'] == 'custom' else 'c') + str(order['renewal_target_id'])\n        target_item = _find_my_orders_item("+actor+".from_user.id, target_cb)\n        if _b67_row(order) or _b67_item(target_item):\n            raise ValueError('composite_unsupported')\n"
  ref=replace(ref,fn,anchor,g+anchor);guards[fn]=g
 yield 'reference',ref
 for fn,actor,anchor in entries:
  g=guards[fn]
  yield 'missing_'+fn,replace(ref,fn,g,'')
  yield 'missing_row_'+fn,replace(ref,fn,'_b67_row(order) or ','')
  yield 'missing_target_'+fn,replace(ref,fn,' or _b67_item(target_item)','')
  yield 'overstrict_'+fn,replace(ref,fn,'if _b67_row(order) or _b67_item(target_item):','if order:')
  yield 'late_publication_'+fn,replace(ref,fn,g,('        await call.answer()\n' if actor=='call' else "        await message.answer('late')\n")+g)
  a,b,body=m.segment(ref,fn);body=body.replace(g,'').rstrip()+'\n'+g+'\n';yield 'late_effects_'+fn,ref[:a]+body+ref[b:]
 for k in ['custom','config','order']:
  yield 'missing_item_'+k,ref.replace("['custom', 'config', 'order']",str([v for v in ['custom','config','order'] if v!=k]))
 for fn in ['cb_pay_customgw_renewal','receive_customgw_phone_renewal']:
  for name,old,new in [('amount','order["final_price"],','order["final_price"]+1,'),('ref','"order", order_id,','"order", order_id+1,'),('phone','customer_phone='+('None' if fn.startswith('cb_') else 'message.contact.phone_number'),"customer_phone='wrong'")]:
   yield name+'_'+fn,replace(ref,fn,old,new)
 yield 'resume_state',replace(ref,'receive_customgw_phone_renewal','await state.set_state(RenewalFlow.waiting_receipt)','await state.set_state(RenewalFlow.waiting_customgw_phone)')
 yield 'prompt_gateway',replace(ref,'_start_customgw_payment','customgw_gateway_id=gw_row["id"]','customgw_gateway_id=gw_row["id"]+1')
 for name,old,new in [
  ('receipt_missing_save','(await asyncio.to_thread(db.set_order_receipt, order_id, file_id, receipt_type))','pass'),
  ('receipt_wrong_file','db.set_order_receipt, order_id, file_id, receipt_type','db.set_order_receipt, order_id, "wrong-file", receipt_type'),
  ('receipt_wrong_type','db.set_order_receipt, order_id, file_id, receipt_type','db.set_order_receipt, order_id, file_id, "document"'),
  ('receipt_missing_notify','await _notify_admins_of_order(bot, order_id, receipt_file_id=file_id, receipt_type=receipt_type)','pass'),
  ('receipt_missing_clear','\n        await state.clear()\n','\n        pass\n'),
  ('receipt_missing_inline','await _send_inline_main_menu(message, message.from_user.id)','pass'),
  ('receipt_menu','reply_markup=kb.menu_for_user(db, message.from_user.id, is_main_bot)','reply_markup=None'),
 ]:yield name,replace(ref,'receive_renewal_receipt',old,new)
 # Renewal branch only: avoid substituting the already accepted custom notifier campaign.
 a,b,body=m.segment(ref,'_notify_admins_of_order');start=body.index('        if order["is_renewal"]:');end=body.index('        product = ',start);branch=body[start:end]
 for name,old,new in [('renewal_caption_amount',"{order['final_price']:,}","{order['final_price']+1:,}"),('renewal_caption_target',"{order['renewal_target_id']}","{order['renewal_target_id']+1}"),('renewal_review_ref','kb.order_review_kb(order_id)','kb.order_review_kb(order_id+1)'),('renewal_admin_link','db.set_order_admin_message, order_id, admin_id, sent.message_id','db.set_order_admin_message, order_id, admin_id, sent.message_id+1')]:
  assert branch.count(old)==1
  yield name,ref[:a]+body[:start]+branch.replace(old,new)+body[end:]+ref[b:]
