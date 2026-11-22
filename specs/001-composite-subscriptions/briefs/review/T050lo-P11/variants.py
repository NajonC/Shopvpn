"""C19 minimal actual-body reference; no downstream deletion replacement."""
import ast
SOURCES=['miniapp/server.py','database.py']
def edit(s,fn,old,new):
 ns=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(ns)==1
 n=ns[0];lines=s.splitlines(True);b=''.join(lines[n.lineno-1:n.end_lineno]);assert b.count(old)==1,(fn,old,b.count(old))
 return ''.join(lines[:n.lineno-1])+b.replace(old,new,1)+''.join(lines[n.end_lineno:])
FN='api_delete_order_config'
PRE='''    _cfg = db.get_config_by_id(config_id)
    _order = db.get_order(_cfg['order_id']) if _cfg and _cfg['assigned_user_id'] == tg_id else None
    _product = db.get_product(_order['product_id']) if _order else None
'''
COND="(_order or {}).get('service_kind') == 'composite' or (_product or {}).get('service_kind') == 'composite'"
G='    if '+COND+":\n        raise HTTPException(403, 'composite_unsupported')\n"
A='    removed = db.delete_owned_config(config_id, tg_id)\n'
def route_variants(s):
 ref=edit(s,FN,A,PRE+G+A);yield 'reference',ref
 yield 'delete_omit',edit(ref,FN,G,'')
 yield 'delete_late',edit(edit(ref,FN,G,''),FN,A,A+G)
 yield 'delete_reason',edit(ref,FN,"'composite_unsupported'","'unsupported'")
 for marker,cond in [('legacy',"(_order or {}).get('service_kind') == 'legacy'"),('missing',"'service_kind' not in (_order or {})"),('unrelated',"any(db.get_product(p['id']).get('service_kind') == 'composite' for p in db.get_all_products())")]:
  yield 'delete_strict_'+marker,edit(ref,FN,COND,'('+COND+') or ('+cond+')')
 for name,old,new in [('config','delete_owned_config(config_id, tg_id)','delete_owned_config(config_id+1, tg_id)'),('owner','delete_owned_config(config_id, tg_id)','delete_owned_config(config_id, tg_id+1)')]:
  yield 'delete_wrong_'+name,edit(ref,FN,old,new)

def variants(s,db):
 for name,value in route_variants(s):yield name,value,db
 ref=list(route_variants(s))[0][1]
 for name,old,new in [('keep_config','DELETE FROM configs WHERE id=?','DELETE FROM configs WHERE id=? AND 0'),('keep_visibility','UPDATE orders SET user_deleted=1 WHERE id=? AND user_id=?','UPDATE orders SET user_deleted=0 WHERE id=? AND user_id=?')]:
  yield 'delete_'+name,ref,edit(db,'delete_owned_config',old,new)

 for name,old,new in [('delete_sibling','conn.execute("DELETE FROM configs WHERE id=?", (config_id,))','conn.execute("DELETE FROM configs WHERE id>=?", (config_id,))'),('hide_sibling','WHERE id=? AND user_id=?", (order_id, user_tg_id)','WHERE id>=? AND user_id=?", (order_id, user_tg_id)')]:
  yield name,ref,edit(db,'delete_owned_config',old,new)
