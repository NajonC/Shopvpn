"""Scratch-only AI confirmation and admin bank/inventory admission references."""
import importlib.util
from pathlib import Path
sp=importlib.util.spec_from_file_location('prior',Path(__file__).resolve().parent.parent/'T050kn-ko/variants.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
SOURCES=['handlers_user.py','admin_panel/server.py']
FNS=['_ai_regenerate_service_access','_ai_transfer_service','_ai_delete_service']
def webreplace(s,fn,old,new):
 a=s.index('def '+fn+'(');b=s.find('\n\n@app.',a)
 if b<0:b=len(s)
 body=s[a:b];assert body.count(old)==1,(fn,old);return s[:a]+body.replace(old,new)+s[b:]
HELPER="""def _b69_composite(row):
    return row is not None and 'service_kind' in row.keys() and row['service_kind']=='composite'


def _b69_bank_admit(config_id):
    row=db.get_config_by_id(config_id)
    if row is None:return
    product=db.get_product(row['product_id']) if row['product_id'] else None
    order=db.get_order(row['order_id']) if row['order_id'] else None
    if any(_b69_composite(r) for r in [row,product,order]):
        raise HTTPException(403,'composite_unsupported')


"""
def variants(ai,web):
 a=ai.replace('    def _find_my_orders_item(',m.HELPER+'    def _find_my_orders_item(',1)
 guard="        if _b68_item(item):\n            raise ValueError('composite_unsupported')\n"
 for fn in FNS:a=m.replace(a,fn,'        if not item',guard+'        if not item')
 w=web.replace('def api_user_config_delete(',HELPER+'def api_user_config_delete(',1)
 # Keep the route decorator on its actual handler, not the inserted helper.
 w=w.replace('@app.delete("/api/user-configs/{config_id}")\n'+HELPER,HELPER+'@app.delete("/api/user-configs/{config_id}")\n',1)
 wg='    _b69_bank_admit(config_id)\n'
 for fn in ['api_user_config_delete','api_delete_config']:
  anchor='    row = db.admin_delete_bank_config' if fn=='api_user_config_delete' else '    db.delete_config'
  w=webreplace(w,fn,anchor,wg+anchor)
 yield 'reference',a,w
 for fn in FNS:
  yield 'missing_'+fn,m.replace(a,fn,guard,''),w
  yield 'overstrict_'+fn,m.replace(a,fn,guard,guard.replace('_b68_item(item)','item')),w
  yield 'late_publication_'+fn,m.replace(a,fn,guard,"        await message.answer('late action')\n"+guard),w
 for k in ['custom','config','order']:yield 'missing_item_'+k,a.replace("['custom', 'config', 'order']",str([x for x in ['custom','config','order'] if x!=k])),w
 for fn in ['api_user_config_delete','api_delete_config']:
  yield 'missing_'+fn,a,webreplace(w,fn,wg,'')
  yield 'overstrict_'+fn,a,webreplace(w,fn,wg,"    raise HTTPException(403,'composite_unsupported')\n")
  yield 'late_audit_'+fn,a,webreplace(w,fn,wg,"    db.log_admin_action(admin['id'],'late','late','config',config_id)\n"+wg)
 for old,new in [("[row,product,order]","[product,order]"),("[row,product,order]","[row,order]"),("[row,product,order]","[row,product]")]:yield 'missing_bank_'+new,a,w.replace(old,new)
 for fn,old,new in [('api_user_config_delete','db.admin_delete_bank_config(config_id)','db.admin_delete_bank_config(config_id+1)'),('api_delete_config','db.delete_config(config_id)','db.delete_config(config_id+1)'),('api_user_config_delete','"config_delete_admin"','"wrong"'),('api_delete_config','"config_delete"','"wrong"')]:yield 'wrong_'+fn+'_'+old,a,webreplace(w,fn,old,new)
