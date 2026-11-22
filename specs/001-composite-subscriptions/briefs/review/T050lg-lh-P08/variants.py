"""C12 scratch-only admission; real inline decoder is unchanged in every variant."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ku-kv/variants.py'
s=importlib.util.spec_from_file_location('accepted_edit',p);mod=importlib.util.module_from_spec(s);s.loader.exec_module(mod)
edit=mod.edit
SOURCES=['handlers_user.py','database.py']
FN='_finalize_dedicated_bot_reseller'
COND="_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
GUARD='''        if req["supply_model"] == "fixed_product":
            import json as _admission_json
            _ids = [req["supply_product_id"]] if req["supply_product_id"] else []
            _text = req["request_text"] or ""
            _marker = "[[RESSELLER_SUPPLY_ITEMS:"
            if _marker in _text:
                _raw, _end = _admission_json.JSONDecoder().raw_decode(_text.split(_marker, 1)[1])
                _ids += [int(_item["product_id"]) for _item in _raw]
            for _pid in _ids:
                _product = db.get_product(_pid)
                if '''+COND+''':
                    await bot.send_message(req["user_id"], 'composite_unsupported')
                    return
'''
CLAIM='        if not (await asyncio.to_thread(db.claim_reseller_request_finalization, req["id"])):\n            return\n'

def variants(source,database):
 ref=edit(source,FN,CLAIM,GUARD+CLAIM)
 yield 'reference',ref,database
 def v(name,old,new):return name,edit(ref,FN,old,new),database
 yield v('omit',GUARD,'')
 x=edit(ref,FN,GUARD,'');yield 'late',edit(x,FN,CLAIM,CLAIM+GUARD),database
 yield v('reason',"'composite_unsupported'","'unsupported'")
 yield v('primary_only_admission','                _ids += [int(_item["product_id"]) for _item in _raw]\n','')
 for marker in ['legacy','missing','unrelated']:
  pred="'service_kind' not in _product.keys()" if marker=='missing' else "_product.get('service_kind') == 'legacy'"
  new='_product and (('+pred+") or _product.get('service_kind') == 'composite')"
  if marker=='unrelated':new='any(db.get_product(p["id"]).get("service_kind") == "composite" for p in db.get_all_products()) or ('+COND+')'
  yield v('strict_'+marker,COND,new)
 for name,old,new in [
  ('registration_owner','token, username, owner_id, owner_name, db_path','token, username, 6102, owner_name, db_path'),
  ('registration_path','owner_name, db_path\n','owner_name, db_path + ".wrong"\n'),
  ('miniapp','reseller_bot_id, bool(req["wants_miniapp"])','reseller_bot_id, False'),
  ('web_enable','db.enable_reseller_web_panel, reseller_bot_id','db.enable_reseller_web_panel, reseller_bot_id + 1'),
  ('start_owner','bot_manager.start_bot(token, db_path, owner_id,','bot_manager.start_bot(token, db_path, 6102,'),
  ('start_flag','is_main_bot=False','is_main_bot=True'),
  ('tenant_custom','reseller_db.set_setting, "custom_config_enabled", wants_custom_config','reseller_db.set_setting, "custom_config_enabled", "0"'),
  ('tenant_id','reseller_db.set_setting, "miniapp_tenant_id", str(reseller_bot_id)','reseller_db.set_setting, "miniapp_tenant_id", "999"'),
  ('status','db.set_reseller_status, owner_id, True','db.set_reseller_status, owner_id, False'),
  ('supply','db.set_reseller_supply_model, owner_id, req["supply_model"], req["supply_product_id"]','db.set_reseller_supply_model, owner_id, "volume_credit", None'),
  ('credit_owner','db.set_reseller_product_credit, owner_id, product_id, quantity','db.set_reseller_product_credit, 6102, product_id, quantity'),
  ('credit_product','db.set_reseller_product_credit, owner_id, product_id, quantity','db.set_reseller_product_credit, owner_id, 3, quantity'),
  ('credit_quantity','db.set_reseller_product_credit, owner_id, product_id, quantity','db.set_reseller_product_credit, owner_id, product_id, quantity + 1'),
  ('panel','db.set_reseller_panel, owner_id, req["panel_server_id"]','db.set_reseller_panel, owner_id, None'),
  ('complete_owner','db.complete_reseller_request, req["id"], owner_id','db.complete_reseller_request, req["id"], 6102'),
  ('owner_notice','await bot.send_message(\n                owner_id,','await bot.send_message(\n                6102,'),
  ('requester_notice','requester_id,\n                    f"✅ آیدی','owner_id,\n                    f"✅ آیدی'),
  ('admin_notice','                    admin_id,','                    6102,'),
 ]:yield v(name,old,new)
 anchor='db.set_reseller_product_credit, owner_id, product_id, quantity,\n                    admin_id=req["reviewed_by"],\n                    reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req[\'id\']}",'
 yield v('credit_admin',anchor,anchor.replace('admin_id=req["reviewed_by"]','admin_id=1'))
 yield v('credit_reason',anchor,anchor.replace('reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req[\'id\']}"','reason="wrong reason"'))
 completion='        (await asyncio.to_thread(db.complete_reseller_request, req["id"], owner_id))\n'
 x=edit(ref,FN,completion,'')
 grant='        if req["supply_model"] == "fixed_product":\n            # درخواست'
 yield 'complete_before_credit',edit(x,FN,grant,completion+grant),database
 yield 'notice_before_complete',edit(x,FN,'        if requester_id != owner_id:\n',completion+'        if requester_id != owner_id:\n'),database
 # Characterized primary-only list allocation must not silently become all-item success.
 yield v('repair_decoder_forbidden','end = text.index("]]", start)','end = text.rindex("]]")')
 old='            conn.execute(\n                "INSERT INTO reseller_credit_log (user_id, delta_gb, reason, admin_id) VALUES (?, ?, ?, ?)",\n                (reseller_id, 0, reason or f"تنظیم موجودی اولیه محصول #{product_id}: {qty}", admin_id),\n            )\n'
 yield 'omit_credit_log',ref,edit(database,'set_reseller_product_credit',old,'')
