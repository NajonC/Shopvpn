"""Scratch-only independent AI mutation/disclosure guards and effects."""
from pathlib import Path
import importlib.util
s=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
replace=m.replace
SOURCES=['handlers_user.py']
HELPER="""    def _b68_row(row):
        return row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite'

    def _b68_item(item):
        return item and any(_b68_row(item.get(k)) for k in ['custom', 'config', 'order'])

"""
FUNCTIONS=['_ai_toggle_auto_renew','_ai_toggle_service_enabled','_ai_rename_service','_ai_send_service_qr','_ai_send_individual_configs']
def variants(source):
 ref=source.replace('    def _find_my_orders_item(',HELPER+'    def _find_my_orders_item(',1)
 guard="        if _b68_item(item):\n            raise ValueError('composite_unsupported')\n"
 for fn in FUNCTIONS:ref=replace(ref,fn,'        if not item',guard+'        if not item')
 yield 'reference',ref
 for fn in FUNCTIONS:
  yield 'missing_'+fn,replace(ref,fn,guard,'')
  yield 'overstrict_'+fn,replace(ref,fn,guard,guard.replace('_b68_item(item)','item'))
  yield 'late_publication_'+fn,replace(ref,fn,guard,"        await message.answer('late action')\n"+guard)
  a,b,body=m.segment(ref,fn);yield 'late_effects_'+fn,ref[:a]+body.replace(guard,'').rstrip()+'\n'+guard+'\n'+ref[b:]
 for k in ['custom','config','order']:yield 'missing_item_'+k,ref.replace("['custom', 'config', 'order']",str([v for v in ['custom','config','order'] if v!=k]))
 for fn,dbmethod in [('_ai_toggle_auto_renew','set_custom_config_auto_renew'),('_ai_toggle_service_enabled','set_custom_config_enabled')]:
  value='enabled' if fn=='_ai_toggle_auto_renew' else 'new_enabled'
  old='db.'+dbmethod+', cc["id"], user_id, '+value
  yield 'wrong_flag_'+fn,replace(ref,fn,old,old.rsplit(', ',1)[0]+', not '+value)
  yield 'wrong_owner_'+fn,replace(ref,fn,old,old.replace('user_id,','user_id+1,'))
  yield 'skip_local_'+fn,replace(ref,fn,'(await asyncio.to_thread('+old+'))','None')
 for fn in FUNCTIONS[:3]:
  a,b,body=m.segment(ref,fn);start=body.index('        (await asyncio.to_thread(\n            db.add_custom_config_history');end=body.index('        ))',start)+len('        ))')
  yield 'skip_history_'+fn,ref[:a]+body[:start]+'        pass'+body[end:]+ref[b:]
  yield 'wrong_history_target_'+fn,replace(ref,fn,'db.add_custom_config_history, cc["id"]','db.add_custom_config_history, cc["id"]+1')
 for name,fn,old,new in [
 ('enabled_remote_value','_ai_toggle_service_enabled','await provider.set_enabled(cc["username"], new_enabled)','await provider.set_enabled(cc["username"], not new_enabled)'),
 ('rename_remote_value','_ai_rename_service','await provider.rename_user(cc["username"], new_label)','await provider.rename_user(cc["username"], "wrong")'),
 ('rename_local_label','_ai_rename_service','db.rename_custom_config, cc["id"], user_id, new_label, panel_username','db.rename_custom_config, cc["id"], user_id, "wrong", panel_username'),
 ('rename_local_owner','_ai_rename_service','db.rename_custom_config, cc["id"], user_id, new_label, panel_username','db.rename_custom_config, cc["id"], user_id+1, new_label, panel_username'),
 ('rename_no_panel_name','_ai_rename_service','panel_username = new_label','panel_username = None'),
 ('qr_recipient','_ai_send_service_qr','bot.send_photo(user_id, photo','bot.send_photo(user_id+1, photo'),
 ('qr_link','_ai_send_service_qr','build_qr_bytes(link)','build_qr_bytes("wrong")'),
 ('qr_bytes','_ai_send_service_qr','BufferedInputFile(build_qr_bytes(link)','BufferedInputFile(b"wrong"'),
 ('links_fetch','_ai_send_individual_configs','fetch_individual_links(link)','fetch_individual_links("https://wrong.example.invalid")'),
 ('links_disclosure','_ai_send_individual_configs','f"`{c}`"','f"`wrong`"'),
 ('links_format','_ai_send_individual_configs','parse_mode="Markdown"','parse_mode=None'),
 ]:yield name,replace(ref,fn,old,new)
