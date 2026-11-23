"""R11/R12 scratch admission only; legacy compact fulfillment remains untouched."""
import ast,importlib.util
from pathlib import Path
p=Path(__file__).parents[1]/'T050ku-kv/variants.py'
spec=importlib.util.spec_from_file_location('prior_no_bot',p);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
edit=prior.edit;SOURCES=prior.SOURCES;WEB=prior.WEB;TG=prior.TG
WG=prior.WEB_GUARD.replace('        for _pid in _admission_ids:', '''        if 'service_kind' in req.keys() and req['service_kind'] == 'composite':
            raise HTTPException(403, 'composite_unsupported')
        for _pid in _admission_ids:''')
TG_G=WG.replace('    ','            ',1) if False else ''.join('        '+line if line.strip() else line for line in WG.splitlines(True))
TG_G=TG_G.replace("raise HTTPException(403, 'composite_unsupported')","await bot.send_message(req['user_id'], 'composite_unsupported')\n                    return",1)
# Product refusal is nested four additional spaces.
TG_G=TG_G.replace("raise HTTPException(403, 'composite_unsupported')","await bot.send_message(req['user_id'], 'composite_unsupported')\n                        return")

def variants(web,tg,database):
 oldref=next(prior.caller_variants(web,tg))[1:]
 ref=[edit(oldref[0],WEB,prior.WEB_GUARD,WG),edit(oldref[1],TG,prior.TG_GUARD,TG_G),database]
 yield 'reference',*ref
 for i,(fn,g,prefix) in enumerate([(WEB,WG,'web'),(TG,TG_G,'telegram')]):
  def v(name,old,new):
   texts=ref.copy();texts[i]=edit(texts[i],fn,old,new);return (prefix+'_'+name,*texts)
  yield v('omit',g,'')
  pred="'service_kind' in req.keys() and req['service_kind'] == 'composite'"
  yield v('request_omit',pred,'False')
  yield v('strict_request',pred,'True')
  yield v('reason_request',g,g.replace("'composite_unsupported'", "'unsupported'",1))
  if i:
   yield v('later_omit','_admission_ids += [int(_item["product_id"]) for _item in _raw_items]','_admission_ids += []')
   yield v('reason_later',"await bot.send_message(req['user_id'], 'composite_unsupported')\n                        return", "await bot.send_message(req['user_id'], 'unsupported')\n                        return")
  # Late guard after actual registration; no synthetic effect substitute.
  indent='    ' if i==0 else '            '
  needle=indent+'        owner_name, db_path, has_live_bot=0,\n'+indent+'    ))\n'
  texts=ref.copy();texts[i]=edit(texts[i],fn,g,'');texts[i]=edit(texts[i],fn,needle,needle+''.join('    '+l if l.strip() else l for l in g.splitlines(True)))
  yield prefix+'_late_registration',*texts
  yield v('owner_requester_swap','owner_id = req["user_id"]','owner_id = req["owner_telegram_id"]')
 # Reuse exact positive mutations at unchanged mechanisms, using new guards.
 for name,*texts in prior.variants(web,tg,database):
  suffix=name.split('_',1)[1] if '_' in name else ''
  if not (suffix.startswith('wrong_') or suffix in ('complete_before_credit','notice_before_complete') or name=='shared_fixed_credit_log_omitted'):continue
  for i,(fn,old,new) in enumerate([(WEB,prior.WEB_GUARD,WG),(TG,prior.TG_GUARD,TG_G)]):texts[i]=edit(texts[i],fn,old,new)
  yield name,*texts
