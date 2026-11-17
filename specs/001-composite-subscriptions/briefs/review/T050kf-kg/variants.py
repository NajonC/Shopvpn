"""Minimal scratch-only independent renewal admission; approved manual kept."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
replace=m.replace
SOURCES=['handlers_user.py']
HELPER="""    def _b66_row(row):
        return row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite'

    def _b66_item(item):
        return item and any(_b66_row(item.get(k)) for k in ['custom', 'config', 'order'])

"""
def variants(source):
 ref=source.replace('    def _find_my_orders_item(',HELPER+'    def _find_my_orders_item(',1);guards={}
 target="        if _b66_item(item):\n            raise ValueError('composite_unsupported')\n"
 for fn in ['receive_renewal_amount','cb_service_renew_pick']:
  ref=replace(ref,fn,'        if not item',target+'        if not item');guards[fn]=target
 stored="        stored_target = (await asyncio.to_thread(db.get_custom_config_by_id if target_kind == 'custom' else db.get_config_by_id, target_id))\n        if _b66_row(stored_target):\n            raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'receive_renewal_amount','        add_volume = amount',stored+'        add_volume = amount')
 prod="        if _b66_row(product):\n            raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'cb_service_renew_pick','        if not product:',prod+'        if not product:')
 for fn in ['cb_pay_card2card_renewal','cb_pay_card_auto_renewal']:
  cond="order['renewal_mode'] != 'full' and " if fn=='cb_pay_card2card_renewal' else ''
  guard="        target_cb = ('x' if order['renewal_target_kind'] == 'custom' else 'c') + str(order['renewal_target_id'])\n        target_item = _find_my_orders_item(call.from_user.id, target_cb)\n        if "+cond+"(_b66_row(order) or _b66_item(target_item)):\n            raise ValueError('composite_unsupported')\n"
  ref=replace(ref,fn,'        await call.answer()\n',guard+'        await call.answer()\n');guards[fn]=guard
 yield 'reference',ref
 for fn,g in guards.items():
  yield 'missing_'+fn,replace(ref,fn,g,'')
  if fn in ('receive_renewal_amount','cb_service_renew_pick'):
   yield 'late_publication_'+fn,replace(ref,fn,g,("        await message.answer('late')\n" if fn=='receive_renewal_amount' else '        await call.answer()\n')+g)
   yield 'overstrict_'+fn,replace(ref,fn,'if _b66_item(item):','if item:')
  else:
   needle='        await _send_card2card_details' if fn=='cb_pay_card2card_renewal' else '        await _send_card_auto_details'
   # Move refusal after actual details/reservation using the next decorator boundary.
   a,b,body=m.segment(ref,fn);body=body.replace(g,'');body=body.rstrip()+'\n'+g+'\n';yield 'late_details_'+fn,ref[:a]+body+ref[b:]
 yield 'missing_product',replace(ref,'cb_service_renew_pick',prod,'')
 yield 'overstrict_product',replace(ref,'cb_service_renew_pick','if _b66_row(product):','if product:')
 yield 'wrong_stored_config_lookup',replace(ref,'receive_renewal_amount',"db.get_custom_config_by_id if target_kind == 'custom' else db.get_config_by_id","db.get_custom_config_by_id")
 yield 'overstrict_stored_mismatch',replace(ref,'receive_renewal_amount',stored,"        if target_kind != item['kind'] or target_id != item[item['kind']]['id']:\n            raise ValueError('composite_unsupported')\n"+stored)
 yield 'missing_stored_target',replace(ref,'receive_renewal_amount',stored,'')
 yield 'overstrict_manual_full',replace(ref,'cb_pay_card2card_renewal',"order['renewal_mode'] != 'full' and ",'')
 yield 'overstrict_auto_legacy',replace(ref,'cb_pay_card_auto_renewal','if (_b66_row(order) or _b66_item(target_item)):','if order:')
 for fn in ['cb_pay_card2card_renewal','cb_pay_card_auto_renewal']:
  yield 'missing_renewal_order_'+fn,replace(ref,fn,'_b66_row(order) or ','')
  yield 'missing_renewal_target_'+fn,replace(ref,fn,' or _b66_item(target_item)','')
 for k in ['custom','config','order']:
  yield 'missing_item_'+k,ref.replace("['custom', 'config', 'order']",str([v for v in ['custom','config','order'] if v!=k]))
 for name,fn,old,new in [
 ('amount_price','receive_renewal_amount','price = amount * rate','price = amount * rate + 1'),
 ('amount_target','receive_renewal_amount','cb_id, mode, target_kind, target_id,','cb_id, mode, target_kind, target_id+1,'),
 ('pick_price','cb_service_renew_pick','price = product["price"]','price = product["price"]+1'),
 ('pick_target','cb_service_renew_pick','cb_id, mode, target_kind, target_id,','cb_id, mode, target_kind, target_id+1,'),
 ('wallet_overdebit','_process_renewal_order','min(wallet_credit, price)','wallet_credit'),
 ('wallet_wrong_owner','_process_renewal_order','db.add_wallet_credit, user_tg_id, -wallet_used','db.add_wallet_credit, user_tg_id+1, -wallet_used'),
 ('wallet_wrong_sign','_process_renewal_order','db.add_wallet_credit, user_tg_id, -wallet_used','db.add_wallet_credit, user_tg_id, wallet_used'),
 ('order_target','_process_renewal_order','user_tg_id, target_kind, target_id, mode','user_tg_id, target_kind, target_id+1, mode'),
 ('order_price','_process_renewal_order','add_volume, add_days, price, wallet_used','add_volume, add_days, price+1, wallet_used'),
 ('order_volume','_process_renewal_order','add_volume, add_days, price, wallet_used','add_volume+1, add_days, price, wallet_used'),
 ('order_days','_process_renewal_order','add_volume, add_days, price, wallet_used','add_volume, add_days+1, price, wallet_used'),
 ('order_wallet_used','_process_renewal_order','add_volume, add_days, price, wallet_used','add_volume, add_days, price, 0'),
 ('wrong_approval','_process_renewal_order','db.approve_renewal_order, order_id','db.approve_renewal_order, order_id+1'),
 ('wrong_refund','_process_renewal_order','db.reject_order, order_id','db.reject_order, order_id+1'),
 ('manual_amount','cb_pay_card2card_renewal','order["final_price"])','order["final_price"]+1)'),
 ('auto_amount','cb_pay_card_auto_renewal','order["final_price"],','order["final_price"]+1,'),
 ('auto_owner','cb_pay_card_auto_renewal','order_id, call.from_user.id,','order_id, call.from_user.id+1,'),
 ('auto_ref','cb_pay_card_auto_renewal','"order", order_id,','"order", order_id+1,'),
 ]:
  if name=='wrong_refund':
   a,b,body=m.segment(ref,fn);assert body.count(old)==3;yield name,ref[:a]+body.replace(old,new)+ref[b:]
  else:yield name,replace(ref,fn,old,new)
