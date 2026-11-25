"""R25 per-caller LM admission at callback/helper/cancel first effect."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
old=load('user_request_prior',ROOT/'T050le-lf/variants.py');w=load('user_request_lm',ROOT/'T050-R-P12/variants.py')
SOURCES=old.SOURCES;FUN=old.FUN;edit=old.edit

def guard(target):return w.guard(target,indent=8)

def variants(source):
 prior=list(old.variants(source));ref=prior[0][1]
 for entry,fn,target,anchor in FUN:ref=edit(ref,fn,old.guard(target),guard(target))
 yield 'reference',ref
 for entry,fn,target,anchor in FUN:
  g=guard(target)
  def v(name,a,b):return entry+'_'+name,edit(ref,fn,a,b)
  yield v('omit',g,'')
  yield v('request_omit',w.REQUEST,'False')
  yield v('later_omit',next(l for l in g.splitlines(True) if '_ids +=' in l),'')
  yield entry+'_late',edit(edit(ref,fn,g,''),fn,anchor,anchor+g)
  yield v('reason_request',"'composite_unsupported'","('unsupported' if _request_composite else 'composite_unsupported')")
  yield v('reason_later',"'composite_unsupported'","('unsupported' if _product_composite else 'composite_unsupported')")
  yield v('strict_legacy',w.REQUEST,w.REQUEST.replace("== 'composite'","in ('legacy','composite')"))
  yield v('strict_missing',w.REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'")
  yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):")
  yield v('strict_nonfixed',g,"        if req['supply_model'] != 'fixed_product':\n"+f"            await {target}.answer('composite_unsupported')\n            return\n"+g)
 for name,text in prior[1:]:
  if name.split('_',1)[1] in ('omit','late','reason','strict_legacy','strict_missing','strict_unrelated','strict_nonfixed'):continue
  for entry,fn,target,anchor in FUN:text=edit(text,fn,old.guard(target),guard(target))
  yield name,text
 # Target binding remains observable even when downstream accepts everything.
 fn='reseller_request_pay';line='await _send_reseller_payment_menu(call.message, req)'
 yield 'pay_target',edit(ref,fn,line,'await _send_reseller_payment_menu(call.message, dict(req, id=999))')
 yield 'pay_no_dispatch',edit(ref,fn,line,'_omitted_helper = _send_reseller_payment_menu')
 yield 'menu_selected_request',edit(ref,'_send_reseller_payment_menu','_reseller_payment_methods(req)','_reseller_payment_methods(db.get_reseller_request(2))')
