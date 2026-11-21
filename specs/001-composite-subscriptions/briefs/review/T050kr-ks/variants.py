"""Scratch-only independent admin custom deletion/transfer guards and effects."""
from pathlib import Path
import importlib.util
sp=importlib.util.spec_from_file_location('bankvariants',Path(__file__).resolve().parent.parent/'T050kp-kq/variants.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
replace=m.webreplace
SOURCES=['admin_panel/server.py']
FNS=['api_admin_custom_config_delete','api_admin_custom_config_transfer']
HELPER="""def _b69_custom_admit(cc):
    order=db.get_order(cc['order_id']) if cc['order_id'] else None
    product=db.get_product(order['product_id']) if order is not None and order['product_id'] else None
    if any(r is not None and 'service_kind' in r.keys() and r['service_kind']=='composite' for r in [cc,order,product]):
        raise HTTPException(403,'composite_unsupported')


"""
def variants(source):
 ref=source.replace('def _admin_get_custom_config_or_404(',HELPER+'def _admin_get_custom_config_or_404(',1)
 guard='    _b69_custom_admit(cc)\n'
 for fn in FNS:ref=replace(ref,fn,'    if cc["source"]',guard+'    if cc["source"]')
 yield 'reference',ref
 for fn in FNS:
  yield 'missing_'+fn,replace(ref,fn,guard,'')
  yield 'overstrict_'+fn,replace(ref,fn,guard,"    raise HTTPException(403,'composite_unsupported')\n")
  yield 'early_audit_'+fn,replace(ref,fn,guard,"    db.log_admin_action(admin['id'],'late','late','user',cc['user_id'])\n"+guard)
 for key in ['cc','order','product']:yield 'missing_metadata_'+key,ref.replace('[cc,order,product]','['+','.join(x for x in ['cc','order','product'] if x!=key)+']')
 for ix,(fn,old,new) in enumerate([
 (FNS[0],'await provider.delete_user(cc["username"])','await provider.delete_user("wrong")'),
 (FNS[0],'db.delete_owned_custom_config, custom_config_id, cc["user_id"]','db.delete_owned_custom_config, custom_config_id+1, cc["user_id"]'),
 (FNS[0],'db.delete_owned_custom_config, custom_config_id, cc["user_id"]','db.delete_owned_custom_config, custom_config_id, cc["user_id"]+1'),
 (FNS[0],'            except Exception:','            except ValueError:'),
 (FNS[0],'"custom_config_delete_admin"','"wrong"'),
 (FNS[1],'db.transfer_custom_config, cc["id"], from_user_id, target_id','db.transfer_custom_config, cc["id"]+1, from_user_id, target_id'),
 (FNS[1],'db.transfer_custom_config, cc["id"], from_user_id, target_id','db.transfer_custom_config, cc["id"], from_user_id+1, target_id'),
 (FNS[1],'db.transfer_custom_config, cc["id"], from_user_id, target_id','db.transfer_custom_config, cc["id"], from_user_id, target_id+1'),
 (FNS[1],'db.add_custom_config_history, cc["id"], "transfer"','db.add_custom_config_history, cc["id"]+1, "transfer"'),
 (FNS[1],'f"از {from_user_id} به {target_id} (پنل وب - {admin[\'username\']})"','"wrong"'),
 (FNS[1],'"custom_config_transfer"','"wrong"'),
 (FNS[1],'await notify_user(target_id,','await notify_user(from_user_id,'),
 (FNS[1],'f"📦 یک کانفیگ («{label}») از طرف مدیریت به حساب شما منتقل شد.\\n"','"wrong"'),
 ]):yield 'wrong_'+str(ix)+'_'+fn+'_'+old,replace(ref,fn,old,new)
 # Move audit before the local mutation and preserve valid calls: effect ordering must detect it.
 for fn in FNS:
  start=ref.index('def '+fn+'(');end=ref.find('\n\n@app.',start);body=ref[start:end]
  aa=body.index('    (await asyncio.to_thread(db.log_admin_action,');bb=body.index('))',aa)+2
  audit=body[aa:bb]+'\n';body=body[:aa]+body[bb:]
  anchor='    (await asyncio.to_thread(db.delete_owned_custom_config' if fn==FNS[0] else '    ok = (await asyncio.to_thread(db.transfer_custom_config'
  body=body.replace(anchor,('    label = cc[\"display_name\"] or cc[\"username\"]\n' if fn==FNS[1] else '')+audit+anchor,1)
  yield 'audit_before_local_'+fn,ref[:start]+body+ref[end:]
 # Remote deletion must precede local deletion in legacy best-effort route.
 fn=FNS[0];line='    (await asyncio.to_thread(db.delete_owned_custom_config, custom_config_id, cc["user_id"]))\n'
 moved=replace(ref,fn,line,'')
 yield 'local_before_remote',replace(moved,fn,'    if cc["panel_server_id"]:',line+'    if cc["panel_server_id"]:')
