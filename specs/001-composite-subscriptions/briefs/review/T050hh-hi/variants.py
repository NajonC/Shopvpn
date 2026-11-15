"""Independent AUTO caller, actual owner/credit/mirror/SQL effects mutations."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('direct_variants',Path(__file__).resolve().parent.parent/'T050hf-hg/variants.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
once,change=mod.once,mod.change
SOURCES=['miniapp/server.py','reseller_auto_provision.py','database.py']
def variants(web,auto,db):
 direct=(Path(__file__).resolve().parents[5]/'direct_panel_provision.py').read_text()
 # Same independently scoped web branch, with its new AUTO test family; no DIRECT mutations counted.
 for name,w,d in mod.variants(web,direct):
  if d==direct:yield name,w,auto,db
 ref=next(mod.variants(web,direct))[1]
 for name,b,a in [('reseller','if not main_db.is_reseller(owner_id):','if False:'),('volume','volume_gb = product["auto_provision_volume_gb"]','volume_gb = 1'),('duration','product["duration_days"] if product["duration_days"] is not None else 30','product["duration_days"] or 30'),('total','total_volume_gb = volume_gb * quantity','total_volume_gb = volume_gb'),('shortage_gb','if credit < total_volume_gb:','if False:'),('shortage_fixed','if remaining < quantity:','if False:'),('inactive','if not server or not server["is_active"]:','if not server:'),('rollback','await provider.delete_user(item["username"])','pass'),('mirror','local_db.get_or_create_mirror_panel_server(server)','server["id"]'),('persist','local_db.add_custom_config(','(lambda *a, **kw: None)('),('owner','user_id, local_panel_id, item["username"]','9999, local_panel_id, item["username"]'),('linkage','order_id=order_id, source=source','order_id=None, source=source'),('fixed_debit','consume_reseller_product_credit(owner_id, fixed_product_id, quantity)','consume_reseller_product_credit(owner_id, fixed_product_id, 1)'),('fixed_overstrict','if remaining < quantity:','if remaining >= quantity:'),('gb_overstrict','if credit < total_volume_gb:','if credit >= total_volume_gb:')]:
  def apply(s):
   if name=='inactive':
    assert s.count(b)==2;return s.replace(b,a)
   return once(s,b,a)
  changed=change(auto,'provision_auto_config',apply)
  if name=='inactive':
   start=db.index('    def get_reseller_panel(');end=db.index('\n    # ----',start)
   selected=db[:start]+once(db[start:end],'WHERE id=? AND is_active=1','WHERE id=?')+db[end:]
   yield 'inactive_combined',ref,changed,selected
  else:yield name,ref,changed,db
 for name,method in [('gb_lost_claim','consume_reseller_credit'),('fixed_lost_claim','consume_reseller_product_credit')]:
  start=db.index('    def '+method+'(');end=db.index('\n    def ',start+10)
  body=db[start:end]
  before='AND reseller_credit_gb >= ?' if method=='consume_reseller_credit' else 'AND qty_remaining >= ?'
  # Keep bind arity valid; remove financial predicate without invalid SQL.
  replacement='AND ? IS NOT NULL'
  yield name,ref,auto,db[:start]+once(body,before,replacement)+db[end:]
