"""Minimal scratch-only isolation reference; caller checks remain independent."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
replace=mod.replace
SOURCES=['handlers_user.py']
FUNCTIONS=['cb_my_orders_view','cb_my_orders_refresh','cb_service_inquiry','cb_my_orders_links','cb_service_qr','cb_service_history']
HELPER="""    def _b65_composite(item):
        return any(row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite' for row in [item.get('custom'), item.get('config'), item.get('order')])

"""
def variants(source):
 ref=source.replace('    def _find_my_orders_item(',HELPER+'    def _find_my_orders_item(',1);guards={}
 for fn in FUNCTIONS:
  guard="        if item and _b65_composite(item):\n            raise ValueError('composite_unsupported')\n"
  anchor='        if not item'
  a,b,body=mod.segment(ref,fn);i=body.index(anchor);ref=ref[:a]+body[:i]+guard+body[i:]+ref[b:];guards[fn]=guard
 filt='        items = [item for item in items if not _b65_composite(item)]\n'
 ref=replace(ref,'_show_my_orders_list','        if not items:',filt+'        if not items:')
 yield 'reference',ref
 for fn,g in guards.items():
  yield 'missing_'+fn,replace(ref,fn,g,'')
  yield 'late_publication_'+fn,replace(ref,fn,g,'        await call.answer()\n'+g)
  yield 'overstrict_'+fn,replace(ref,fn,'if item and _b65_composite(item):','if item:')
 yield 'missing_list',replace(ref,'_show_my_orders_list',filt,'')
 yield 'overstrict_list',replace(ref,'_show_my_orders_list',filt,'        items = []\n')
 for source in ['custom','config','order']:
  yield 'missing_predicate_'+source,ref.replace("item.get('"+source+"')",'None')
 for name,fn,old,new in [
 ('wrong_detail_link','_my_orders_item_text','fetch_sub_info(sub_url)',"fetch_sub_info('https://wrong.example.invalid')"),
 ('wrong_inquiry_user','cb_service_inquiry','provider.get_user_usage(cc["username"])',"provider.get_user_usage('beta')"),
 ('wrong_links_url','cb_my_orders_links','fetch_individual_links(link)',"fetch_individual_links('https://wrong.example.invalid')"),
 ('wrong_qr_url','cb_service_qr','build_qr_bytes(link)',"build_qr_bytes('https://wrong.example.invalid')"),
 ('wrong_history_id','cb_service_history','db.get_custom_config_history, cc["id"]','db.get_custom_config_history, cc["id"]+1'),
 ]:yield name,replace(ref,fn,old,new)
