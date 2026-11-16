"""Exact independent rejection caller mutations and actual rejection SQL."""
from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parent.parent/'T050ir-is/variants.py'
spec=importlib.util.spec_from_file_location('reject_variants',p);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
once=prior.once;change=prior.change
SOURCES=['admin_panel/server.py','database.py']
def variants(web,db):
    yield 'reference',web,db
    for name,b,a in [
      ('admission', 'if not topup or topup["status"] != "pending":','if False:'),
      ('overstrict','if not topup or topup["status"] != "pending":','if True:'),
      ('reject_result','if not (await asyncio.to_thread(db.reject_topup, topup_id)):','if False:'),
      ('lookup_reference','db.get_topup, topup_id','db.get_topup, topup_id+1'),
      ('reject_reference','db.reject_topup, topup_id','db.reject_topup, topup_id+1'),
      ('log_actor','admin["id"], "topup_reject"','123, "topup_reject"'),
      ('log_action','"topup_reject"','"wrong"'),
      ('log_details',"{admin['username']}",'wrong'),
      ('log_record','"topup", topup_id','"topup", topup_id+1'),
      ('notify_owner','notify_user(topup["user_id"]','notify_user(9999'),
      ('notify_text','⛔️ درخواست شارژ کیف پول شما رد شد.','wrong'),
      ('result','return {"ok": True}','return {"ok": False}'),
    ]:yield name,change(web,'api_reject_topup',lambda s:once(s,b,a)),db
    def skip(s,text):return ''.join(l for l in s.splitlines(keepends=True) if text not in l)
    for name,text in [('skip_log','db.log_admin_action'),('skip_notify','await notify_user')]:
        yield name,change(web,'api_reject_topup',lambda s:skip(s,text)),db
    for name,d in prior.variants(db):
        if name!='reference':yield name+'_sql',web,d

    def reorder(s):
        lines=s.splitlines(keepends=True)
        log=next(l for l in lines if 'db.log_admin_action' in l)
        lines.remove(log)
        i=next(i for i,l in enumerate(lines) if 'if not (await asyncio.to_thread(db.reject_topup' in l)
        lines.insert(i,log)
        return ''.join(lines)
    yield 'log_before_reject',change(web,'api_reject_topup',reorder),db
