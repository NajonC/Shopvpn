"""P06 independent user callback/helper guards, scratch-only source edits."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ku-kv/variants.py'
s=importlib.util.spec_from_file_location('p04',p);p04=importlib.util.module_from_spec(s);s.loader.exec_module(p04)
edit=p04.edit
SOURCES=['handlers_user.py']
COND="_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
def guard(target):
 return '''        if req["supply_model"] == "fixed_product" and req["supply_product_id"]:
            _product = db.get_product(req["supply_product_id"])
            if '''+COND+':\n'+f"                await {target}.answer('composite_unsupported'"+(', show_alert=True' if target=='call' else '')+')\n                return\n'
FUN=[('pay','reseller_request_pay','call','        await call.answer()\n'),('menu','_send_reseller_payment_menu','target','        methods = await _reseller_payment_methods(req)\n'),('cancel','reseller_request_cancel','call','        (await asyncio.to_thread(db.set_reseller_request_status, request_id, "cancelled"))\n')]
def variants(source):
 ref=source
 for entry,fn,target,anchor in FUN:ref=edit(ref,fn,anchor,guard(target)+anchor)
 yield 'reference',ref
 for entry,fn,target,anchor in FUN:
  g=guard(target)
  def v(n,o,r):return entry+'_'+n,edit(ref,fn,o,r)
  yield v('omit',g,'')
  x=edit(ref,fn,g,'');yield entry+'_late',edit(x,fn,anchor,anchor+g)
  yield v('reason',"'composite_unsupported'","'unsupported'")
  for marker in ['legacy','missing','unrelated']:
   pred="'service_kind' not in _product.keys()" if marker=='missing' else "_product.get('service_kind') == 'legacy'"
   new='_product and (('+pred+") or _product.get('service_kind') == 'composite')"
   if marker=='unrelated':new='any(db.get_product(p["id"]).get("service_kind") == "composite" for p in db.get_all_products()) or ('+COND+')'
   yield v('strict_'+marker,COND,new)
  yield v('strict_nonfixed',g,'        if req["supply_model"] != "fixed_product":\n'+f"            await {target}.answer('composite_unsupported')\n            return\n"+g)
 for name,fn,old,new in [
  ('menu_price','_send_reseller_payment_menu',"{req['price_toman']:,}",'{12001:,}'),
  ('menu_tier','_send_reseller_payment_menu','db.get_reseller_tier, req["tier_code"]','db.get_reseller_tier, "bronze"'),
  ('menu_methods','_send_reseller_payment_menu','kb.reseller_payment_choice_kb(db, methods)','kb.reseller_payment_choice_kb(db, ["wallet"])'),
  ('menu_no_publication','_send_reseller_payment_menu','        await target.answer(\n','        return\n        await target.answer(\n'),
  ('cancel_target','reseller_request_cancel','db.set_reseller_request_status, request_id,','db.set_reseller_request_status, 2,'),
  ('cancel_status','reseller_request_cancel','request_id, "cancelled"','request_id, "rejected"'),
  ('cancel_message','reseller_request_cancel','❌ انصراف داده شد.','wrong message'),
 ]:yield name,edit(ref,fn,old,new)
 fn='reseller_request_cancel';line='        (await asyncio.to_thread(db.set_reseller_request_status, request_id, "cancelled"))\n'
 x=edit(ref,fn,line,'');yield 'cancel_order',edit(x,fn,'        await call.answer()\n',line+'        await call.answer()\n')
 fn='_send_reseller_payment_menu';line='        tier = await asyncio.to_thread(db.get_reseller_tier, req["tier_code"]) if req["tier_code"] else None\n'
 x=edit(ref,fn,line,'');anchor='        methods = await _reseller_payment_methods(req)\n';yield 'menu_read_order',edit(x,fn,anchor,line+anchor)
 fn='reseller_request_pay';line='        await call.answer()\n';x=edit(ref,fn,line,'');anchor='        await _send_reseller_payment_menu(call.message, req)\n';yield 'pay_answer_order',edit(x,fn,anchor,anchor+line)
