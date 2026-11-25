"""R23/R24 LM guards at six independent first effects; scratch use only."""
import importlib.util,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
old=load('dedicated_preparation_prior',ROOT/'T050li-lj/variants.py')
w=load('dedicated_lm',ROOT/'T050-R-P12/variants.py')
SOURCES=old.SOURCES;FUN=old.FUN;edit=old.edit

def guard(entry,target):
 g=w.guard(target,indent=8)
 return re.sub(r'\breq\b','_req',g) if entry=='token' else g

def variants(source,database):
 prior=list(old.variants(source,database));ref=prior[0][1]
 for entry,fn,target,anchor in FUN:
  ref=edit(ref,fn,old.guard(target,'_req' if entry=='token' else 'req'),guard(entry,target))
 yield 'reference',ref,database
 for entry,fn,target,anchor in FUN:
  g=guard(entry,target);request=re.sub(r'\breq\b','_req',w.REQUEST) if entry=='token' else w.REQUEST
  def v(name,a,b):return entry+'_'+name,edit(ref,fn,a,b),database
  yield v('omit',g,'')
  yield v('request_omit',request,'False')
  line=next(l for l in g.splitlines(True) if '_ids +=' in l)
  yield v('later_omit',line,'')
  # Move after the exact first irreversible/observable effect, preserving runtime validity.
  lateanchor=anchor
  if entry=='selfok':lateanchor='        await state.clear()\n        await _finalize_dedicated_bot_reseller(req, bot, dispatcher)\n'
  elif entry=='externalok':lateanchor='        except Exception:\n            pass\n'
  elif entry=='externalno':lateanchor='        (await asyncio.to_thread(\n            db.set_reseller_request_status, request_id, "awaiting_bot_info", owner_telegram_id=None\n        ))\n'
  elif entry=='token':lateanchor='        await temp_bot.session.close()\n        if (await asyncio.to_thread(db.get_reseller_bot_by_token, token)):'
  if entry=='selfok':replacement='        await state.clear()\n'+g+'        await _finalize_dedicated_bot_reseller(req, bot, dispatcher)\n'
  elif entry=='token':replacement='        await temp_bot.session.close()\n'+g+'        if (await asyncio.to_thread(db.get_reseller_bot_by_token, token)):'
  else:replacement=lateanchor+g
  yield entry+'_late',edit(edit(ref,fn,g,''),fn,lateanchor,replacement),database
  yield v('reason_request',"'composite_unsupported'","('unsupported' if _request_composite else 'composite_unsupported')")
  yield v('reason_later',"'composite_unsupported'","('unsupported' if _product_composite else 'composite_unsupported')")
  yield v('strict_legacy',request,request.replace("== 'composite'","in ('legacy','composite')"))
  req='_req' if entry=='token' else 'req'
  yield v('strict_missing',request,f"'service_kind' not in {req}.keys() or {req}['service_kind'] is None or {req}['service_kind']=='composite'")
  yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):")
  yield v('strict_nonfixed',g,f"        if {req}['supply_model'] != 'fixed_product':\n            await {target}.answer('composite_unsupported')\n            return\n"+g)
 # Reexecute positive target, payload, state, recipient and order rules at the expanded selectors.
 for name,text,dbtext in prior[1:]:
  if name.split('_',1)[1] in ('omit','late','reason','strict_legacy','strict_missing','strict_unrelated'):continue
  for entry,fn,target,anchor in FUN:text=edit(text,fn,old.guard(target,'_req' if entry=='token' else 'req'),guard(entry,target))
  yield name,text,dbtext
 for entry,fn in [('selfok','reseller_request_owner_id_confirmed'),('externalok','reseller_request_owner_confirm_external')]:
  anchor='await _finalize_dedicated_bot_reseller(req, bot, dispatcher)'
  for key,new in [('request',"dict(req, id=999)"),('bot','None'),('dispatcher','None')]:
   args={'request':f'{new}, bot, dispatcher','bot':f'req, {new}, dispatcher','dispatcher':f'req, bot, {new}'}[key]
   # Dispatcher stand-in must be executable and expose storage, avoiding setup exceptions.
   if key=='dispatcher':args="req, bot, type('WrongDispatcher', (), {'storage': None})()"
   yield entry+'_finalizer_'+key,edit(ref,fn,anchor,'await _finalize_dedicated_bot_reseller('+args+')'),database
