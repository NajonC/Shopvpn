"""Scratch-only request caller dispatch and exact legacy effect variants."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
replace=mod.replace
SOURCES=['handlers_user.py']
def variants(source):
 ref=source;guards={}
 menu="        original_products = products\n        products = [p for p in products if not ('service_kind' in p.keys() and p['service_kind'] == 'composite')]\n        if original_products and not products:\n            raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'_resreq_ask_supply_product','        if not products:',menu+'        if not products:');guards['_resreq_ask_supply_product']=menu
 pick="        if product is not None and 'service_kind' in product.keys() and product['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'reseller_request_supply_product','        if not product:',pick+'        if not product:');guards['reseller_request_supply_product']=pick
 qty="        stored = await state.get_data()\n        selected = await asyncio.to_thread(db.get_product, stored['resreq_supply_product_id']) if stored.get('resreq_supply_model') == 'fixed_product' and stored.get('resreq_supply_product_id') else None\n        if selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'reseller_request_supply_qty','        tier = await _resreq_tier(state)',qty+'        tier = await _resreq_tier(state)');guards['reseller_request_supply_qty']=qty
 fin="        selected = await asyncio.to_thread(db.get_product, supply_product_id) if supply_model == 'fixed_product' and supply_product_id else None\n        if selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'_resreq_finalize','        await state.clear()',fin+'        await state.clear()');guards['_resreq_finalize']=fin
 request="        selected = await asyncio.to_thread(db.get_product, req['supply_product_id']) if req['supply_model'] == 'fixed_product' and req['supply_product_id'] else None\n        if ('service_kind' in req.keys() and req['service_kind'] == 'composite') or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite'):\n            raise ValueError('composite_unsupported')\n"
 for fn,anchor in [('reseller_request_choose_payment','        allowed ='),('reseller_request_payment_phone','        key ='),('reseller_request_receipt_catch','            file_id, receipt_type = _receipt_payload(message)')]:
  g=request if 'receipt' not in fn else ''.join('    '+l+'\n' for l in request.splitlines())
  ref=replace(ref,fn,anchor,g+anchor);guards[fn]=g
 yield 'reference',ref
 for fn,g in guards.items():
  yield 'missing_'+fn,replace(ref,fn,g,'')
  strict=g.replace("== 'composite'","!= 'composite'")
  if fn=='_resreq_ask_supply_product':strict="        products = [p for p in products if 'service_kind' in p.keys() and p['service_kind'] != 'composite']\n"
  yield 'overstrict_'+fn,replace(ref,fn,g,strict)
 for fn in ['reseller_request_choose_payment','reseller_request_payment_phone','reseller_request_receipt_catch']:
  for label,old in [('request_only'," or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite')"),('product_only',"('service_kind' in req.keys() and req['service_kind'] == 'composite') or ")]:yield label+'_'+fn,replace(ref,fn,old,'')
  g=guards[fn];late=replace(ref,fn,g,'')
  if 'choose' in fn:late=replace(late,fn,'        amount =',g+'        amount =')
  elif 'receipt' in fn:late=replace(late,fn,'            caption = (\n                f"💳 رسید',g+'            caption = (\n                f"💳 رسید')
  else:
   a,b,body=mod.segment(late,fn);late=late[:a]+body.rstrip()+'\n'+g+'\n'+late[b:]
  yield 'late_'+fn,late
 for fn,anchor in [('_resreq_finalize','        user_id ='),('reseller_request_supply_qty','        await _resreq_finalize(message, state)')]:
  yield 'late_'+fn,replace(replace(ref,fn,guards[fn],''),fn,anchor,guards[fn]+anchor)
 for label,fn,old,new in [
  ('wrong_quantity','reseller_request_supply_qty','resreq_supply_qty=int(text)','resreq_supply_qty=int(text)+1'),
  ('wrong_request_owner','_resreq_finalize','db.create_reseller_request, user_id,','db.create_reseller_request, 1002,'),
  ('wrong_request_quantity','_resreq_finalize','supply_model, supply_product_id, supply_qty, bot_choice','supply_model, supply_product_id, supply_qty+1, bot_choice'),
  ('wrong_request_product','_resreq_finalize','supply_model, supply_product_id, supply_qty, bot_choice','supply_model, 3, supply_qty, bot_choice'),
  ('suppress_admin','_resreq_finalize','for admin_id in _senior_admin_ids():','for admin_id in []:'),
  ('no_method_write','reseller_request_choose_payment','await asyncio.to_thread(db.set_reseller_request_status, req["id"], "awaiting_payment", payment_method=method)','await asyncio.sleep(0)'),
  ('wrong_amount','reseller_request_choose_payment','amount = int(req["price_toman"] or 0)','amount = int(req["price_toman"] or 0)+1'),
  ('wrong_phone','reseller_request_payment_phone','customer_phone=phone',"customer_phone='00000000000'"),
  ('wrong_phone_amount','reseller_request_payment_phone','int(req["price_toman"]), label','int(req["price_toman"])+1, label'),
  ('phone_not_cleared','reseller_request_payment_phone','            await state.clear()\n            await message.answer("💠','            await state.get_data()\n            await message.answer("💠'),
  ('receipt_no_persist','reseller_request_receipt_catch','(await asyncio.to_thread(db.set_reseller_request_receipt, req["id"], file_id, receipt_type))','None'),
  ('receipt_no_admin','reseller_request_receipt_catch','for admin_id in _senior_admin_ids():','for admin_id in []:'),
  ('receipt_wrong_amount','reseller_request_receipt_catch',"{req['price_toman']:,}","{req['price_toman']+1:,}"),
  ('nonfixed_forbidden','reseller_request_choose_payment','        allowed =',"        if req['supply_model'] != 'fixed_product':\n            raise ValueError('composite_unsupported')\n        allowed ="),
 ]:yield label,replace(ref,fn,old,new)
