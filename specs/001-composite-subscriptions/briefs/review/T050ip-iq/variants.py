"""Independent admin caller mutations, plus actual approval and wallet SQL."""
from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parent.parent/'T050in-io/variants.py'
spec=importlib.util.spec_from_file_location('previous_variants',p);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
once=prior.once;change=prior.change
SOURCES=['admin_panel/server.py','database.py']
def variants(web,db):
    yield 'reference',web,db
    for name,b,a in [
      ('missing','if not topup:','if False:'),
      ('overstrict','if not topup:','if True:'),
      ('approval_result','if not (await asyncio.to_thread(db.approve_topup, topup_id)):','if False:'),
      ('lookup_reference','db.get_topup, topup_id','db.get_topup, topup_id+1'),
      ('approval_reference','db.approve_topup, topup_id','db.approve_topup, topup_id+1'),
      ('log_actor','admin["id"], "topup_approve"','123, "topup_approve"'),
      ('log_action','"topup_approve"','"wrong"'),
      ('log_record','"topup", topup_id','"topup", topup_id+1'),
      ('notify_owner','notify_user(topup["user_id"]','notify_user(9999'),
      ('notify_amount',"{topup['amount']:,}",'{7:,}'),
      ('result','return {"ok": True}','return {"ok": False}'),
    ]:yield name,change(web,'api_approve_topup',lambda s:once(s,b,a)),db
    def skipline(s,text):return ''.join(l for l in s.splitlines(keepends=True) if text not in l)
    for name,text in [('skip_log','db.log_admin_action'),('skip_notify','await notify_user')]:
        yield name,change(web,'api_approve_topup',lambda s:skipline(s,text)),db
    for name,_,d in prior.variants('',db):
        if name not in ['reference','missing_guard']:yield name+'_sql',web,d
