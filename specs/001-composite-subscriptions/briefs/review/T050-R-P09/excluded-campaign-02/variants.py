"""R13 scratch-only request admission; accepted C12 product guard unchanged."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050lg-lh-P08/variants.py'
s=importlib.util.spec_from_file_location('c12',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
SOURCES=m.SOURCES
REQUEST='''        if req['supply_model'] == 'fixed_product' and 'service_kind' in req.keys() and req['service_kind'] == 'composite':
            await bot.send_message(req['user_id'], 'composite_unsupported')
            return
'''
def variants(source,database):
 accepted=list(m.variants(source,database));base=accepted[0][1]
 ref=m.edit(base,m.FN,m.CLAIM,REQUEST+m.CLAIM)
 yield 'reference',ref,database
 yield 'wrong_claim',m.edit(ref,m.FN,'db.claim_reseller_request_finalization, req["id"]','db.claim_reseller_request_finalization, req["id"] + 1'),database
 yield 'omit_request',base,database
 yield 'late_request',m.edit(ref,m.FN,REQUEST+m.CLAIM,m.CLAIM+REQUEST),database
 yield 'reason_request',m.edit(ref,m.FN,REQUEST,REQUEST.replace("'composite_unsupported'","'unsupported'")),database
 yield 'strict_request',m.edit(ref,m.FN,REQUEST,REQUEST.replace("req['service_kind'] == 'composite'","req['service_kind'] in ('composite','legacy')")),database
 # Re-execute unchanged positive mechanisms on the new selected-request controls.
 for name,src,db in accepted[1:]:
  if name in {'omit','late','reason','primary_only_admission','strict_legacy','strict_missing','strict_unrelated'}:continue
  yield 'C12_'+name,m.edit(src,m.FN,m.CLAIM,REQUEST+m.CLAIM) if m.CLAIM in src else src,db
