"""R08 source-derived pre-upsert admission; executable only in scratch."""
import ast
SOURCES=['miniapp/server.py','database.py']
def edit(s,fn,old,new):
 ns=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(ns)==1
 n=ns[0];lines=s.splitlines(True);b=''.join(lines[n.lineno-1:n.end_lineno]);assert b.count(old)==1,(fn,old,b.count(old))
 return ''.join(lines[:n.lineno-1])+b.replace(old,new,1)+''.join(lines[n.end_lineno:])
def kind(o):return f"({o}['service_kind'] if {o} is not None and 'service_kind' in {o}.keys() else None)"
AUTH='get_verified_user';FN='api_delete_order_config'
PRE='''    if getattr(request.scope.get('endpoint'), '__name__', '') == 'api_delete_order_config':
        config_id = int(request.path_params['config_id'])
        db = tenant.db
        tg_id = tg_user['id']
        _cfg = db.get_config_by_id(config_id)
        _owned = _cfg is not None and _cfg['assigned_user_id'] == tg_id
        _order = db.get_order(_cfg['order_id']) if _owned and _cfg['order_id'] else None
        _product = db.get_product(_order['product_id']) if _order else None
'''
PRED=' or '.join(kind(o)+" == 'composite'" for o in ['_cfg','_order','_product'])
G='        if _owned and ('+PRED+"):\n            raise HTTPException(403, 'composite_unsupported')\n"
BLOCK=PRE+G
U='    tg_user = result["user"]\n';RETURN='    return tg_user["id"], tenant.db, tenant\n'
def variants(s,db):
 ref=edit(s,AUTH,'def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):','def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):')
 ref=edit(ref,AUTH,U,U+BLOCK)
 yield 'reference',ref,db
 yield 'omit',edit(ref,AUTH,BLOCK,''),db
 for obj in ['_cfg','_order','_product']:
  yield 'omit_'+obj,edit(ref,AUTH,kind(obj)+" == 'composite'",'False'),db
 yield 'postupsert',edit(edit(ref,AUTH,BLOCK,''),AUTH,RETURN,BLOCK+RETURN),db
 # Route guard retains explicit refusal but is after real auth and destructive SQL.
 late=edit(ref,AUTH,BLOCK,'')
 route='\n'.join(x[4:] if x.startswith('    ') else x for x in PRE.split('\n',1)[1].split('\n')[3:])
 guard='\n'.join(x[4:] if x.startswith('    ') else x for x in G.split('\n'))
 yield 'late_delete',edit(late,FN,'    removed = db.delete_owned_config(config_id, tg_id)\n',route+'    removed = db.delete_owned_config(config_id, tg_id)\n'+guard),db
 yield 'reason',edit(ref,AUTH,"'composite_unsupported'","'unsupported'"),db
 for name,extra in [('legacy',kind('_order')+" == 'legacy'"),('missing',"_order is not None and 'service_kind' not in _order.keys()"),('unrelated',"any("+kind("db.get_product(p['id'])")+" == 'composite' for p in db.get_all_products())")]:
  yield 'strict_'+name,edit(ref,AUTH,PRED,'('+PRED+') or ('+extra+')'),db
 yield 'foreign_disclosure',edit(ref,AUTH,'if _owned and (','if ('),db
 yield 'before_signature',edit(edit(ref,AUTH,BLOCK,''),AUTH,'    result = validate_init_data(x_init_data, tenant.bot_token)\n',"    raise HTTPException(403, 'composite_unsupported')\n    result = validate_init_data(x_init_data, tenant.bot_token)\n"),db
 for name,old,new in [('wrong_config','delete_owned_config(config_id, tg_id)','delete_owned_config(config_id+1, tg_id)'),('wrong_owner','delete_owned_config(config_id, tg_id)','delete_owned_config(config_id, tg_id+1)'),('duplicate','    return {"status": "ok"}','    db.delete_owned_config(config_id, tg_id)\n    return {"status": "ok"}'),('payload','return {"status": "ok"}','return {"status": "wrong"}')]:
  yield name,edit(ref,FN,old,new),db
 for name,old,new in [('keep_config','DELETE FROM configs WHERE id=?','DELETE FROM configs WHERE id=? AND 0'),('keep_visibility','UPDATE orders SET user_deleted=1 WHERE id=? AND user_id=?','UPDATE orders SET user_deleted=0 WHERE id=? AND user_id=?'),('delete_sibling','conn.execute("DELETE FROM configs WHERE id=?", (config_id,))','conn.execute("DELETE FROM configs WHERE id>=?", (config_id,))'),('hide_sibling','WHERE id=? AND user_id=?", (order_id, user_tg_id)','WHERE id>=? AND user_id=?", (order_id, user_tg_id)')]:
  yield name,ref,edit(db,'delete_owned_config',old,new)
 for name,old,new in [('auth_username','tg_user.get("username")','"wrong"'),('auth_db','tenant.db.add_or_update_user','main_db.add_or_update_user')]:
  if name=='auth_db':continue # main tenant uses main_db already; no false behavioral kill
  yield name,edit(ref,AUTH,old,new),db
 for obj in ['_cfg','_order','_product']:
  yield 'row_regression_'+obj,edit(ref,AUTH,kind(obj),f"({obj} or {{}}).get('service_kind')"),db
