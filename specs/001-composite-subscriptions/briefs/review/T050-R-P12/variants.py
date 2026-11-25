"""R18/R19 scratch admission at each registered/resumed first effect; no producer guard."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
m=load('review_legacy_variants',ROOT/'T050lc-ld/variants.py')
w=load('web_stored_guard',ROOT/'T050-R-P11/variants.py')
SOURCES=m.SOURCES;edit=m.edit;REQUEST=w.REQUEST

def guard(target='call',indent=12):
 g=''.join(' '*(indent-4)+line for line in w.G.splitlines(True))
 old=' '*(indent+8)+"raise HTTPException(403, 'composite_unsupported')\n"
 new=' '*(indent+8)+f"await {target}.answer('composite_unsupported'"+(', show_alert=True' if target=='call' else '')+')\n'+' '*(indent+8)+'return\n'
 assert g.count(old)==1
 return g.replace(old,new)
G=guard();M=guard('message');T=guard(indent=16)

def variants(source):
 old=list(m.variants(source));ref=old[0][1]
 for entry,fn in m.FUN:
  oldguard=m.T if entry=='toggle' else m.M if entry=='price' else m.G
  newguard=T if entry=='toggle' else M if entry=='price' else G
  ref=edit(ref,fn,oldguard,newguard)
 yield 'reference',ref
 for entry,fn in m.FUN:
  g=T if entry=='toggle' else M if entry=='price' else G
  def change(text,old,new):
   if entry=='toggle':
    start=text.index(m.RESOLVE,text.index('async def '+fn));end=text.index('            if parts[1] != "ok":',start)
   elif entry=='confirm':
    start=text.index('            price = data.get("resreq_price")',text.index('async def '+fn));end=text.index('            commission_percent =',start)
   else:return edit(text,fn,old,new)
   body=text[start:end];assert body.count(old)==1,(entry,old);return text[:start]+body.replace(old,new)+text[end:]
  def v(name,old,new):return entry+'_'+name,change(ref,old,new)
  yield v('omit',g,'')
  yield v('request_omit',REQUEST,'False')
  line=next(l for l in g.splitlines(True) if '_ids +=' in l)
  yield v('later_omit',line,'')
  x=change(ref,g,'')
  anchor={'approve':'            panels = (await asyncio.to_thread(db.get_panel_servers, active_only=True))\n','panel':'            await state.set_state(AdminResellerRequestFlow.waiting_price)\n','price':'            tier = (await asyncio.to_thread(db.get_reseller_tier, req["tier_code"])) if req["tier_code"] else None\n','toggle':'                    try:\n','confirm':'            if not req or not price or req["status"] != "pending_review":\n'}[entry]
  late=''.join('    '+l for l in g.splitlines(True)) if entry=='toggle' else g
  yield entry+'_late',edit(x,fn,anchor,late+anchor)
  yield v('reason_request',"'composite_unsupported'","('unsupported' if _request_composite else 'composite_unsupported')")
  yield v('reason_later',"'composite_unsupported'","('unsupported' if _product_composite else 'composite_unsupported')")
  yield v('strict_legacy',REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')")
  yield v('strict_missing',REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'")
  yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):")
  if entry=='toggle':yield v('lookup_bypass',m.RESOLVE+T,'')
 # Reexecute unchanged exact target/state/price/method/audit/recipient/order mechanisms.
 for name,text in old[1:]:
  if name.split('_',1)[1] in ('omit','late','reason','strict_legacy','strict_missing','strict_unrelated'):continue
  for entry,fn in m.FUN:
   text=edit(text,fn,m.T if entry=='toggle' else m.M if entry=='price' else m.G,T if entry=='toggle' else M if entry=='price' else G)
  yield name,text
