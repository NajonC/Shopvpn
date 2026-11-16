"""Minimal scratch-only ordinary invoice admission reference, preserving manual card."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('catalog_variants',Path(__file__).resolve().parent.parent/'T050jj-jk/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
segment=mod.segment
SOURCES=['handlers_user.py']
def replace(s,fn,old,new):
 a,b,body=segment(s,fn);assert body.count(old)==1,(fn,old,body.count(old));return s[:a]+body.replace(old,new)+s[b:]
def variants(source):
 guards={};ref=source
 for name in ['cb_pay_card_auto_order','cb_pay_crypto_order']:
  guard="        selected = (await asyncio.to_thread(db.get_product, order['product_id']))\n        if ('service_kind' in order.keys() and order['service_kind'] == 'composite') or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite'):\n            raise ValueError('composite_unsupported')\n"
  ref=replace(ref,name,'        err = ',guard+'        err = ');guards[name]=guard
 yield 'reference',ref
 for name,guard in guards.items():
  yield 'missing_'+name,replace(ref,name,guard,'')
  yield 'order_only_'+name,replace(ref,name," or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite')",'')
  yield 'product_only_'+name,replace(ref,name,"('service_kind' in order.keys() and order['service_kind'] == 'composite') or ",'')
  yield 'overstrict_'+name,replace(ref,name,"order['service_kind'] == 'composite'","order['service_kind'] != 'composite'")
  anchor='        intro_lines = []' if name=='cb_pay_card_auto_order' else '        product = (await asyncio.to_thread(db.get_product, order["product_id"]))'
  yield 'late_'+name,replace(replace(ref,name,guard,''),name,anchor,guard+anchor)
 # An unapproved blanket manual-card ban must be detected by allowed-composite controls.
 yield 'overstrict_manual',replace(ref,'cb_pay_card2card_order','        err = ',"        if 'service_kind' in order.keys() and order['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n        err = ")
 for name,fn,old,new in [
 ('auto_amount','cb_pay_card_auto_order','order["final_price"],','order["final_price"]+1,'),
 ('crypto_amount','cb_pay_crypto_order','order["final_price"],','order["final_price"]+1,'),
 ('crypto_owner','cb_pay_crypto_order','tenant_id, call.from_user.id,','tenant_id, 1002,'),
 ('manual_amount','cb_pay_card2card_order','order["final_price"])','order["final_price"]+1)'),
 ('manual_quantity','cb_pay_card2card_order',"order['quantity']} عدد","1} عدد"),
 ('crypto_url','cb_pay_crypto_order','url=result["invoice_url"]','url="https://wrong.example.invalid"'),
 ('auto_status','_send_card_auto_details',"invoice['invoice_id']","'wrong'"),
 ]:yield name,replace(ref,fn,old,new)
