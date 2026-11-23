"""R14/R15 scratch-only predicates, actual approval bodies/SQL/decoders retained."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ky-kz/variants.py'
s=importlib.util.spec_from_file_location('p03',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
SOURCES=m.SOURCES
REQUEST="'service_kind' in req.keys() and req['service_kind'] == 'composite'"
WG="    if req['supply_model'] == 'fixed_product' and ("+REQUEST+"):\n        raise HTTPException(403, 'composite_unsupported')\n"
# R14 retains its accepted list predicate in addition to the independently missing request predicate.
WG+=m.WG
TG='''            if req['supply_model'] == 'fixed_product':
                import json as _selector_json
                _ids = [req['supply_product_id']] if req['supply_product_id'] else []
                _text = req['request_text'] or ''
                if '[[RESSELLER_SUPPLY_ITEMS:' in _text:
                    _raw, _end = _selector_json.JSONDecoder().raw_decode(_text.split('[[RESSELLER_SUPPLY_ITEMS:',1)[1])
                    _ids += [int(_item['product_id']) for _item in _raw]
                _request_composite = '''+REQUEST+'''
                _product_composite = any(_p and 'service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in (db.get_product(_id) for _id in _ids))
                if _request_composite or _product_composite:
                    await call.answer('composite_unsupported',show_alert=True)
                    return
'''
def variants(web,tg):
 old=list(m.variants(web,tg))
 def upgrade(texts):
  x=list(texts)
  x[0]=m.edit(x[0],m.WEB,m.WG,WG);x[1]=m.edit(x[1],m.TG,m.TG_G,TG)
  # Keep downstream finalizers permissive: their guards cannot conceal caller admission.
  x[0]=m.edit(x[0],m.p04.WEB,m.p04.WEB_GUARD,'')
  x[1]=m.edit(x[1],m.p04.TG,m.p04.TG_GUARD,'')
  return x
 ref=upgrade(old[0][1:]);yield 'reference',*ref
 for i,(fn,g,prefix,indent) in enumerate([(m.WEB,WG,'web','    '),(m.TG,TG,'telegram','            ')]):
  def v(name,old,new):
   x=ref.copy();x[i]=m.edit(x[i],fn,old,new);return prefix+'_'+name,*x
  yield v('omit',g,'')
  yield v('request_omit',REQUEST,'False')
  x=ref.copy();x[i]=m.edit(x[i],fn,g,'');x[i]=m.edit(x[i],fn,indent+'(await asyncio.to_thread(db.log_admin_action, \n',g+indent+'(await asyncio.to_thread(db.log_admin_action, \n');yield prefix+'_late',*x
  if i==0:
   head=WG.split(m.WG)[0]
   yield v('reason_request',head,head.replace("'composite_unsupported'","'unsupported'"))
  else:
   yield v('reason_request',"'composite_unsupported'","('unsupported' if _request_composite else 'composite_unsupported')")
   yield v('reason_later',"'composite_unsupported'","('unsupported' if _product_composite else 'composite_unsupported')")
  yield v('strict',REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('composite','legacy')")
  if i==1:yield v('later_omit',"                    _ids += [int(_item['product_id']) for _item in _raw]\n",'')
 # Reexecute accepted independent exact argument/FSM/audit/order mechanisms.
 skip={'omit','late','reason','strict_legacy','strict_missing','strict_unrelated','primary_only'}
 for name,*texts in old[1:]:
  if name.split('_',1)[1] in skip:continue
  if name.endswith('_finalizer_before_audit'):
   i=0 if name.startswith('C04_') else 1;fn=m.WEB if i==0 else m.TG;indent='    ' if i==0 else '            '
   x=ref.copy();start=x[i].index(indent+'(await asyncio.to_thread(db.log_admin_action, ',x[i].index('async def '+fn))
   end=x[i].index(indent+'))',start)+len(indent+'))\n');audit=x[i][start:end]
   x[i]=m.edit(x[i],fn,audit,'')
   if i==0:
    anchor='        await _finalize_no_bot_reseller_request_web(req, request)\n    return {"ok": True}'
    x[i]=m.edit(x[i],fn,anchor,'        await _finalize_no_bot_reseller_request_web(req, request)\n'+audit+'    return {"ok": True}')
   else:
    anchor='            try:\n                await call.message.edit_caption(caption=(call.message.caption or "") + "\\n\\n✅ پرداخت تایید شد.")'
    x[i]=m.edit(x[i],fn,anchor,audit+anchor)
   yield name,*x
  else:yield name,*upgrade(texts)
