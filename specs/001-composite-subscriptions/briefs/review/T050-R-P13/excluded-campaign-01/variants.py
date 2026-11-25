"""R20/R21 native-safe LM references at each first effect, source-only."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
m=load('termination_prior',ROOT/'T050-R-P01/variants.py')
w=load('termination_lm',ROOT/'T050-R-P12/variants.py')
SOURCES=m.SOURCES;edit=m.edit;REQUEST=w.REQUEST

def guard(target):
 g=w.guard(target).replace("if req['supply_model']", "if req and req['supply_model']")
 return g

def variants(source):
 ref=source
 for entry,fn,target,anchor in m.FUN:ref=edit(ref,fn,anchor,guard(target)+anchor)
 yield 'reference',ref
 for entry,fn,target,anchor in m.FUN:
  g=guard(target)
  def v(name,old,new):return entry+'_'+name,edit(ref,fn,old,new)
  yield v('omit',g,'')
  yield v('request_omit',REQUEST,'False')
  line=next(l for l in g.splitlines(True) if '_ids +=' in l)
  yield v('later_omit',line,'')
  yield entry+'_late',edit(edit(ref,fn,g,''),fn,anchor,anchor+g)
  yield v('reason_request',"'composite_unsupported'","('unsupported' if _request_composite else 'composite_unsupported')")
  yield v('reason_later',"'composite_unsupported'","('unsupported' if _product_composite else 'composite_unsupported')")
  yield v('strict_legacy',REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')")
  yield v('strict_missing',REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'")
  yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):")
 # Reexecute unchanged exact target/status/FSM/audit/recipient and ordering rules.
 for name,text in list(m.variants(source))[1:]:
  if name.startswith('row_regression_'):continue
  if name.split('_',1)[1] in ('omit','late','reason','strict_legacy','strict_missing','strict_unrelated'):continue
  for entry,fn,target,anchor in m.FUN:text=edit(text,fn,m.guard(target),guard(target))
  yield name,text
