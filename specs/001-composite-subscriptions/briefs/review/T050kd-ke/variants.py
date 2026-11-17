"""Scratch-only reference for two independent entry callbacks."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
replace=m.replace
SOURCES=['handlers_user.py']
HELPER="""    def _b66_composite(item):
        return any(row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite' for row in [item.get('custom'), item.get('config'), item.get('order')])

"""
def variants(source):
 ref=source.replace('    def _find_my_orders_item(',HELPER+'    def _find_my_orders_item(',1)
 guard="        if item and _b66_composite(item):\n            raise ValueError('composite_unsupported')\n"
 for fn in ['cb_service_toggle','cb_service_renew_start']:ref=replace(ref,fn,'        if not item',guard+'        if not item')
 filt="        products = [p for p in products if 'service_kind' not in p.keys() or p['service_kind'] != 'composite']\n"
 ref=replace(ref,'cb_service_renew_start','            if not products:',filt.replace('        products','            products')+'            if not products:')
 yield 'reference',ref
 yield 'missing_menu_product_filter',replace(ref,'cb_service_renew_start',filt.replace('        products','            products'),'')
 yield 'overstrict_menu_product_filter',replace(ref,'cb_service_renew_start',filt.replace('        products','            products'),'            products = []\n')
 yield 'wrong_panel_menu',replace(ref,'cb_service_renew_start','p["provision_server_id"] == current_panel_id','True')
 for fn in ['cb_service_toggle','cb_service_renew_start']:
  yield 'missing_'+fn,replace(ref,fn,guard,'')
  yield 'late_publication_'+fn,replace(ref,fn,guard,'        await call.answer()\n'+guard)
  yield 'overstrict_'+fn,replace(ref,fn,'if item and _b66_composite(item):','if item:')
 yield 'wrong_toggle_user',replace(ref,'cb_service_toggle','provider.set_enabled(cc["username"], new_enabled)',"provider.set_enabled('beta', new_enabled)")
 yield 'wrong_toggle_value',replace(ref,'cb_service_toggle','provider.set_enabled(cc["username"], new_enabled)','provider.set_enabled(cc["username"], not new_enabled)')
 yield 'missing_toggle_local',replace(ref,'cb_service_toggle','db.set_custom_config_enabled, cc["id"], user_tg_id, new_enabled','db.set_custom_config_enabled, cc["id"], user_tg_id+1, new_enabled')
 yield 'missing_toggle_history',replace(ref,'cb_service_toggle','db.add_custom_config_history, cc["id"], "toggle"','db.add_custom_config_history, cc["id"]+1, "toggle"')
 yield 'wrong_renew_target',replace(ref,'cb_service_renew_start','renew_target_id=target_id','renew_target_id=target_id+1')
 yield 'wrong_renew_rate',replace(ref,'cb_service_renew_start','renew_rate=rate','renew_rate=rate+1')
 yield 'wrong_plan_mode',replace(ref,'cb_service_renew_start','kb.renewal_plans_kb(products, mode, cb_id)',"kb.renewal_plans_kb(products, 'time', cb_id)")

 for category in ['custom','config','order']:
  yield 'missing_predicate_'+category,ref.replace("item.get('"+category+"')",'None')
