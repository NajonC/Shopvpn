"""R28/R29 per-caller L admission before independent SQL or typed dispatch.

Database settlement remains unchanged. Guard decoder is scratch admission only;
legacy request fulfillment decoder/primary-only behavior is preserved.
"""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
extra=load('extra_prior',ROOT/'T050ef-eg/variants.py');web=load('web_prior',ROOT/'T050id-ie/variants.py');base=load('compact_guard',ROOT/'T050-R-P11/variants.py')
SOURCES=['extra_gateway_payment.py','miniapp/server.py','database.py'];edit=base.edit
EG=extra.GUARD
WG='''    with db._get_conn() as _selector_conn:
        req = _selector_conn.execute("SELECT * FROM reseller_requests WHERE id=?", (invoice['ref_id'],)).fetchone()
'''+base.G.replace("if req['supply_model'] == 'fixed_product':", "if req is not None and req['supply_model'] == 'fixed_product':").replace("raise HTTPException(403, 'composite_unsupported')","raise ValueError('composite_unsupported')")
HELP='''def _review_blocked_reseller(db, invoice):
    if invoice['kind'] != 'reseller_request':
        return False
    req = db.get_reseller_request(int(invoice['ref_id']))
'''+base.G.replace("if req['supply_model'] == 'fixed_product':", "if req is not None and req['supply_model'] == 'fixed_product':").replace("raise HTTPException(403, 'composite_unsupported')",'return True')+'    return False\n'
ENTRIES={'extra':(0,'_finalize_reseller',EG),'deliver':(0,'deliver',EG),'web':(1,'_complete_reseller_gateway_payment',WG)}
EXPECT={}
def variants(payment,server,db):
 EXPECT.clear();ep=next(extra.variants(payment,db))[1];ep=extra.change(ep,'_review_blocked_reseller',lambda s:HELP)
 wp=edit(server,'_complete_reseller_gateway_payment','    request_id = int(invoice["ref_id"])',WG+'    request_id = int(invoice["ref_id"])')
 ref=[ep,wp,db];yield 'reference',*ref
 for e,(i,fn,g) in ENTRIES.items():
  def changed(name,a,b,marker='later',reason='composite later settlement reached SQL/tier/notice/handoff',helper=False):
   text=list(ref);text[i]=edit(text[i],'_review_blocked_reseller' if helper else fn,a,b)
   key=e+'_'+name;EXPECT[key]=(e,marker,reason);return key,*text
  yield changed('omit',g,'')
  # Shared resolver mutations are emitted per independently selected caller and
  # targeted only to that caller's cases; no identical source counted twice.
  if e!='deliver':
   segment=HELP if e=='extra' else WG;line=next(l for l in segment.splitlines(True) if '_ids +=' in l)
   yield changed('primary_only',line,'',helper=e=='extra')
  else:
   # Inline a primary-only copy solely at deliver, retaining helper admission.
   text=list(ref);primary=HELP.replace('_review_blocked_reseller','_review_dispatch_primary').replace(next(l for l in HELP.splitlines(True) if '_ids +=' in l),'')
   text[0]=primary+'\n'+edit(text[0],fn,EG,EG.replace('_review_blocked_reseller','_review_dispatch_primary'))
   EXPECT['deliver_primary_only']=(e,'later','composite later settlement reached SQL/tier/notice/handoff');yield 'deliver_primary_only',*text
  text=list(ref)
  if e=='deliver':
   text[i]=edit(text[i],fn,g,'');line='        return await _finalize_reseller(db, bot, invoice)'
   replacement='        _delivered = await _finalize_reseller(db, bot, invoice)\n'+''.join('    '+l for l in g.splitlines(True))+'        return _delivered'
   text[i]=edit(text[i],fn,line,replacement)
  else:
   text[i]=edit(text[i],fn,g,'');anchor='    req = await asyncio.to_thread(db.get_reseller_request, request_id)'
   text[i]=edit(text[i],fn,anchor,g+anchor)
  EXPECT[e+'_late']=(e,'later','composite later settlement reached SQL/tier/notice/handoff');yield e+'_late',*text
  yield changed('reason','composite_unsupported','unsupported',reason='explicit later settlement composite reason')
  # Mutate caller predicate alone for strictness while preserving the downstream.
  yield changed('strict_legacy',g,g.replace('if _review_blocked_reseller(db, invoice):',"if db.get_reseller_request(int(invoice['ref_id']))['service_kind']=='legacy' or _review_blocked_reseller(db, invoice):") if e!='web' else g.replace(base.REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')"),'legacy','permitted settlement remains allowed' if e=='web' else 'exact typed selected invoice handoff before effects' if e=='deliver' else 'selected settlement SQL committed before notice')
  yield changed('strict_missing',g,g.replace('if _review_blocked_reseller(db, invoice):',"if db.get_reseller_request(int(invoice['ref_id']))['service_kind'] is None or _review_blocked_reseller(db, invoice):") if e!='web' else g.replace(base.REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'"),'None','permitted settlement remains allowed' if e=='web' else 'exact typed selected invoice handoff before effects' if e=='deliver' else 'selected settlement SQL committed before notice')
  strict="any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products())"
  yield changed('strict_unrelated',g,g.replace('if _review_blocked_reseller(db, invoice):','if '+strict+' or _review_blocked_reseller(db, invoice):') if e!='web' else g.replace('if _request_composite or _product_composite:','if '+strict+' or _request_composite or _product_composite:'),'unrelated','permitted settlement remains allowed' if e=='web' else 'exact typed selected invoice handoff before effects' if e=='deliver' else 'selected settlement SQL committed before notice')
  prefix="    if db.get_reseller_request(int(invoice['ref_id']))['supply_model'] != 'fixed_product':\n"+('        raise ValueError(\'composite_unsupported\')\n' if e=='web' else '        return "composite_unsupported"\n')
  yield changed('strict_nonfixed',g,prefix+g,'nonfixed','permitted settlement remains allowed' if e=='web' else 'exact typed selected invoice handoff before effects' if e=='deliver' else 'selected settlement SQL committed before notice')
 changes=[
 ('extra_target','extra','request_id = int(invoice["ref_id"])','request_id = 2','unrelated colliding order and sibling retained'),
 ('extra_recipient','extra','req["user_id"],','invoice["user_id"],','exact selected extra requester and payload'),
 ('extra_callback','extra','resreq_continue:{request_id}','resreq_continue:{request_id+1}','exact selected extra continuation'),
 ('extra_label','extra',"label = f\"{tier['icon']} {tier['title']}\" if tier else \"نمایندگی\"",'label = "wrong label"','exact selected extra requester and payload'),
 ('extra_tier_lookup','extra','db.get_reseller_tier, req["tier_code"]','db.get_reseller_tier, "vip"','selected tier access follows committed SQL'),
 ('extra_repeat','extra','✅ این پرداخت قبلاً ثبت شده است.','wrong repeat','already-settled return preserved'),
 ('deliver_target','deliver','_finalize_reseller(db, bot, invoice)','_finalize_reseller(db, bot, dict(invoice, ref_id=2))','exact typed selected invoice handoff before effects'),
 ('deliver_omit_dispatch','deliver','return await _finalize_reseller(db, bot, invoice)','return "permitted handoff"','exact typed selected invoice handoff before effects'),
 ('web_target','web','request_id = int(invoice["ref_id"])','request_id = 2','unrelated colliding order and sibling retained'),
 ('web_recipient','web','"chat_id": req["user_id"]','"chat_id": invoice["user_id"]','exact tenant token selected requester and continuation'),
 ('web_token','web','{tenant.bot_token}','wrong-token','exact tenant token selected requester and continuation'),
 ('web_callback','web','resreq_continue:{request_id}','resreq_continue:{request_id+1}','exact tenant token selected requester and continuation'),
 ('web_tier_lookup','web','db.get_reseller_tier, req["tier_code"]','db.get_reseller_tier, "vip"','selected tier access follows committed SQL'),
 ('deliver_bot','deliver','_finalize_reseller(db, bot, invoice)','_finalize_reseller(db, None, invoice)','exact typed selected invoice handoff before effects'),
 ('web_repeat','web','if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id):\n        return False','if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id):\n        return True','already-settled return preserved'),
 ]
 for name,e,a,b,reason in changes:
  i,fn,_=ENTRIES[e];texts=list(ref);texts[i]=edit(texts[i],fn,a,b);EXPECT[name]=(e,'legacy',reason);yield name,*texts
 # Same count: real selected settlement is deferred until AFTER notification.
 # Fetch/label/send behavior retained, preview status chosen from actual request.
 for e in ('extra','web'):
  i,fn,g=ENTRIES[e];texts=list(ref)
  old='    if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id):\n        return '+('False' if e=='web' else '"✅ این پرداخت قبلاً ثبت شده است."')+'\n'
  replacement='    _prior_req = db.get_reseller_request(request_id)\n    if not _prior_req or _prior_req["status"] != "awaiting_payment":\n        return '+('False' if e=='web' else '"✅ این پرداخت قبلاً ثبت شده است."')+'\n'
  x=edit(texts[i],fn,old,replacement)
  x=edit(x,fn,'    tier = await asyncio.to_thread(db.get_reseller_tier, req["tier_code"])', '    req = dict(req, status="awaiting_bot_info")\n    tier = await asyncio.to_thread(db.get_reseller_tier, req["tier_code"])')
  # The original read is retained; status preview drives the same outgoing body.
  anchor='    return True\n' if e=='web' else '    return ""\n'
  texts[i]=edit(x,fn,anchor,'    await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id)\n'+anchor)
  EXPECT[e+'_notice_before_sql']=(e,'legacy','selected settlement SQL committed before notice');yield e+'_notice_before_sql',*texts

 texts=list(ref);texts[2]=edit(texts[2],'complete_reseller_request_gateway_payment','self.switch_agent_tier(req["user_id"], req["tier_code"])','self.switch_agent_tier(6102, req["tier_code"])')
 EXPECT['sql_tier_owner']=('web','legacy','exact selected SQL tier target and owner');yield 'sql_tier_owner',*texts
