"""Scratch-only independent order/product admission and caller effect mutations."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('catalog_variants',Path(__file__).resolve().parent.parent/'T050jj-jk/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
segment=mod.segment
SOURCES=['handlers_user.py']
def replace(s,fn,old,new):
 a,b,body=segment(s,fn);assert body.count(old)==1,(fn,old,body.count(old));return s[:a]+body.replace(old,new)+s[b:]
FUNCTIONS=['cb_pay_abangateway_order','cb_pay_blupal_order','cb_pay_noapay_order','cb_pay_customgw_order','receive_customgw_phone_order']
def variants(source):
 guards={};ref=source
 for name in FUNCTIONS:
  guard="        selected = (await asyncio.to_thread(db.get_product, order['product_id']))\n        if ('service_kind' in order.keys() and order['service_kind'] == 'composite') or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite'):\n            raise ValueError('composite_unsupported')\n"
  anchor='        await state.set_state(BuyFlow.waiting_receipt)' if name=='receive_customgw_phone_order' else '        err = '
  ref=replace(ref,name,anchor,guard+anchor);guards[name]=guard
 yield 'reference',ref
 for name,guard in guards.items():
  yield 'missing_'+name,replace(ref,name,guard,'')
  yield 'order_only_'+name,replace(ref,name," or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite')",'')
  yield 'product_only_'+name,replace(ref,name,"('service_kind' in order.keys() and order['service_kind'] == 'composite') or ",'')
  yield 'overstrict_'+name,replace(ref,name,"order['service_kind'] == 'composite'","order['service_kind'] != 'composite'")
  anchor='        await message.answer("⏳ در حال ساخت فاکتور...", reply_markup=ReplyKeyboardRemove())' if name=='receive_customgw_phone_order' else ('        if await _start_customgw_payment(' if name=='cb_pay_customgw_order' else '        product = (await asyncio.to_thread(db.get_product, order["product_id"]))')
  yield 'late_'+name,replace(replace(ref,name,guard,''),name,anchor,guard+anchor)
 for name in FUNCTIONS:
  yield 'amount_'+name,replace(ref,name,'order["final_price"],','order["final_price"]+1,')
  owner='message.from_user.id' if name=='receive_customgw_phone_order' else 'call.from_user.id'
  # Only invoice arguments, leaving real contact/authority preconditions valid.
  needle=('order_id, '+owner+', order["final_price"]') if 'customgw' in name else ('tenant_id, '+owner+', "order", order_id')
  yield 'owner_'+name,replace(ref,name,needle,needle.replace(owner,'1002'))
 for name in FUNCTIONS[:3]:
  yield 'status_'+name,replace(ref,name,"invoice_row['id']","999")
 yield 'skip_phone_prompt',replace(ref,'_start_customgw_payment','if not custom_gateway_payment.gateway_requires_phone','if True or not custom_gateway_payment.gateway_requires_phone')
 yield 'wrong_phone',replace(ref,'receive_customgw_phone_order','customer_phone=message.contact.phone_number','customer_phone=None')
 yield 'wrong_resume_state',replace(ref,'receive_customgw_phone_order','await state.set_state(BuyFlow.waiting_receipt)','await state.set_state("wrong")')
 yield 'wrong_prompt_state',replace(ref,'_start_customgw_payment','await state.set_state(phone_state)','await state.set_state("wrong")')
 yield 'wrong_prompt_gateway',replace(ref,'_start_customgw_payment','customgw_gateway_id=gw_row["id"]','customgw_gateway_id=999')
