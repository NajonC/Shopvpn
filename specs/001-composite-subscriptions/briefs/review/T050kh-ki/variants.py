"""Scratch-only invoice isolation; no main-store manual payment prohibition."""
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
 guard="""        target_cb = ('x' if order['renewal_target_kind'] == 'custom' else 'c') + str(order['renewal_target_id'])
        target_item = _find_my_orders_item(call.from_user.id, target_cb)
        if _b67_row(order) or _b67_item(target_item):
            raise ValueError('composite_unsupported')
"""
 fns=['cb_pay_'+e+'_renewal' for e in ['crypto','abangateway','blupal','noapay']]
 for fn in fns:ref=replace(ref,fn,'        await call.answer("در حال ساخت فاکتور...")',guard+'        await call.answer("در حال ساخت فاکتور...")')
 yield 'reference',ref
 for fn in fns:
  yield 'missing_'+fn,replace(ref,fn,guard,'')
  a,b,body=m.segment(ref,fn);body=body.replace(guard,'').rstrip()+'\n'+guard+'\n';yield 'late_invoice_'+fn,ref[:a]+body+ref[b:]
  yield 'late_'+fn,replace(ref,fn,guard,'        await call.answer()\n'+guard)
  yield 'missing_row_'+fn,replace(ref,fn,'_b67_row(order) or ','')
  yield 'missing_target_'+fn,replace(ref,fn,' or _b67_item(target_item)','')
  yield 'overstrict_'+fn,replace(ref,fn,'if _b67_row(order) or _b67_item(target_item):','if order:')
  for label,old,new in [('amount','order["final_price"],','order["final_price"]+1,'),('owner','tenant_id, call.from_user.id,','tenant_id, call.from_user.id+1,'),('ref','"order", order_id,','"order", order_id+1,')]:
   yield label+'_'+fn,replace(ref,fn,old,new)
 for k in ['custom','config','order']:
  yield 'missing_item_'+k,ref.replace("['custom', 'config', 'order']",str([v for v in ['custom','config','order'] if v!=k]))
