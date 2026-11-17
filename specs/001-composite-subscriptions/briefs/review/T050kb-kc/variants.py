"""Scratch-only independent delete and cut-access admission/effect mutations."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('prior',Path(__file__).resolve().parent.parent/'T050jz-ka/variants.py');prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
replace=prior.replace
SOURCES=['handlers_user.py']
FUNCTIONS=['cb_my_orders_delete_ask','cb_my_orders_delete_confirm','cb_service_cut_ask','cb_service_cut_confirm']
def variants(source):
 ref=next(prior.variants(source))[1];guards={}
 for fn in FUNCTIONS:
  guard="        if item and _b65_composite(item):\n            raise ValueError('composite_unsupported')\n"
  if fn=='cb_my_orders_delete_confirm':
   guard="        item = _find_my_orders_item(user_tg_id, cb_id)\n"+guard
   anchor='        kind = cb_id[0]';ref=replace(ref,fn,anchor,guard+anchor)
  else:
   a,b,body=prior.mod.segment(ref,fn);i=body.index('        if not item');ref=ref[:a]+body[:i]+guard+body[i:]+ref[b:]
  guards[fn]=guard
 yield 'reference',ref
 for fn,g in guards.items():
  yield 'missing_'+fn,replace(ref,fn,g,'')
  yield 'overstrict_'+fn,replace(ref,fn,'if item and _b65_composite(item):','if item:')
  yield 'late_publication_'+fn,replace(ref,fn,g,'        await call.answer()\n'+g)
 # Selected-config and selected-order markers independently matter in direct confirm.
 for src in ['config','order']:
  g=guards['cb_my_orders_delete_confirm'];weaker=g.replace('_b65_composite(item)',"_b65_composite({k:v for k,v in item.items() if k != "+repr(src)+"})")
  # Each weaker mutant targets a distinct projected marker using selection in verifier.
  yield 'missing_direct_'+src,replace(ref,'cb_my_orders_delete_confirm',g,weaker)
 for name,fn,old,new in [
 ('wrong_delete_owner','cb_my_orders_delete_confirm','db.delete_owned_config, item_id, user_tg_id','db.delete_owned_config, item_id, 5102'),
 ('wrong_custom_delete_owner','cb_my_orders_delete_confirm','db.delete_owned_custom_config, item_id, user_tg_id','db.delete_owned_custom_config, item_id, 5102'),
 ('wrong_delete_user','cb_my_orders_delete_confirm','provider.delete_user(cc_row["username"])',"provider.delete_user('beta')"),
 ('no_local_delete','cb_my_orders_delete_confirm','(await asyncio.to_thread(db.delete_owned_custom_config, item_id, user_tg_id))','None'),
 ('wrong_revoke_user','cb_service_cut_confirm','provider.revoke_credentials(cc["username"])',"provider.revoke_credentials('beta')"),
 ('wrong_url','cb_service_cut_confirm','db.update_custom_config_subscription_url, cc["id"], result.subscription_url',"db.update_custom_config_subscription_url, cc[\"id\"], 'https://wrong.example.invalid'"),
 ('wrong_url_id','cb_service_cut_confirm','db.update_custom_config_subscription_url, cc["id"], result.subscription_url','db.update_custom_config_subscription_url, cc["id"]+1, result.subscription_url'),
 ('no_history','cb_service_cut_confirm','(await asyncio.to_thread(db.add_custom_config_history, cc["id"], "cut_access", "دسترسی قطع و لینک جدید صادر شد"))','None'),
 ('wrong_history_id','cb_service_cut_confirm','db.add_custom_config_history, cc["id"], "cut_access"','db.add_custom_config_history, cc["id"]+1, "cut_access"'),
 ('wrong_delete_confirmation','cb_my_orders_delete_ask','kb.my_order_delete_confirm_kb(cb_id)',"kb.my_order_delete_confirm_kb('x999')"),
 ('wrong_cut_confirmation','cb_service_cut_ask','kb.service_cut_confirm_kb(cb_id)',"kb.service_cut_confirm_kb('x999')"),
 ]:yield name,replace(ref,fn,old,new)
 for fn,anchor in [('cb_my_orders_delete_confirm','        await _show_my_orders_list(call.message, user_tg_id, edit=True)'),('cb_service_cut_confirm','        if result.subscription_url:')]:
  g=guards[fn];condition="        if item and _b65_composite(item):\n            raise ValueError('composite_unsupported')\n"
  yield 'late_effect_'+fn,replace(replace(ref,fn,condition,''),fn,anchor,condition+anchor)
 # Preserve legacy provider-error delete semantics; move SQL before remote to expose ordering.
 local='                (await asyncio.to_thread(db.delete_owned_custom_config, item_id, user_tg_id))\n'
 yield 'delete_local_before_remote',replace(replace(ref,'cb_my_orders_delete_confirm',local,''),'cb_my_orders_delete_confirm','                if cc_row["panel_server_id"]:',local+'                if cc_row["panel_server_id"]:')
 url='            (await asyncio.to_thread(db.update_custom_config_subscription_url, cc["id"], result.subscription_url))\n';hist='        (await asyncio.to_thread(db.add_custom_config_history, cc["id"], "cut_access", "دسترسی قطع و لینک جدید صادر شد"))\n'
 yield 'history_before_url',replace(replace(ref,'cb_service_cut_confirm',hist,''),'cb_service_cut_confirm','        if result.subscription_url:',hist+'        if result.subscription_url:')
