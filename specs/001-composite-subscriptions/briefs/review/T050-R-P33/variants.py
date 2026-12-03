"""R53/R54 selector O: source-derived typed resolution and seven independent bindings."""
import ast
SOURCES=['miniapp/server.py']
EXPECT={}
BINDINGS={'crypto':('new_product','api_order_crypto_invoice'),'abangateway':('custom_target','api_order_abangateway_invoice'),'blupal':('pool_product','api_order_blupal_invoice'),'noapay':('custom_product','api_order_noapay_invoice'),'extra':('new_product','api_order_extra_gateway_invoice'),'custom':('custom_target','api_order_custom_gateway_invoice'),'card_auto':('pool_target','api_order_card_auto_invoice')}
HELPER='''def _p33_selected(db, oid, actor):
    order = db.get_order(oid)
    if order is None or order["user_id"] != actor or order["status"] != "pending":
        return False
    rows = []
    if order["is_renewal"] and order["renewal_target_kind"] == "custom":
        target = db.get_custom_config_owned(order["renewal_target_id"], actor)
        rows.append(target)
        if target is not None and target["product_id"] is not None:
            rows.append(db.get_custom_config_product(target["product_id"]))
    elif order["is_renewal"] and order["renewal_target_kind"] == "config":
        target = db.get_config_by_id(order["renewal_target_id"])
        if target is not None and target["assigned_user_id"] == actor:
            rows.append(target)
            rows.append(db.get_product(target["product_id"]))
    elif order["is_custom_config"] and order["custom_product_id"] is not None:
        rows.append(db.get_custom_config_product(order["custom_product_id"]))
    return any(row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite" for row in rows)


def _p33_require(db, oid, actor, reason="composite_unsupported"):
    if _p33_selected(db, oid, actor):
        raise HTTPException(403, reason)


'''
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
 n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];lines=s.splitlines(keepends=True)
 return ''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:])
def pre(binding):
 name=BINDINGS[binding][1]
 return f'    if operation == {name!r}:\n        _p33_require(tenant.db, int(request.path_params["order_id"]), tg_user["id"])\n'
def variants(source):
 ref=once(source,'def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):',HELPER+'async def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):')
 block='    operation = getattr(request.scope.get("endpoint"), "__name__", "")\n'+''.join(pre(k) for k in BINDINGS)
 ref=change(ref,'get_verified_user',lambda s:once(s,'    tg_user = result["user"]\n','    tg_user = result["user"]\n'+block))
 for binding,(_,name) in BINDINGS.items():
  anchor='    _require_extra_gateway(db, tenant, gateway)' if binding=='extra' else '    order = db.get_order(order_id)'
  ref=change(ref,name,lambda s:once(s,anchor,'    _p33_require(db, order_id, tg_id)\n'+anchor))
 yield 'reference',ref
 def emit(key,fn,binding,mode,reason,func=None):
  s=change(ref,func,fn) if func else fn(ref);assert s!=ref;ast.parse(s);EXPECT[key]=[(binding,mode,reason)];return key,s
 for binding,(_,name) in BINDINGS.items():
  g=pre(binding)
  yield emit(binding+'_bypass',lambda s:once(s,g,''),binding,'protected','selected signed pre-request SQL','get_verified_user')
  yield emit(binding+'_late',lambda s:once(once(s,g,''),'    return tg_user["id"], tenant.db, tenant',g+'    return tg_user["id"], tenant.db, tenant'),binding,'protected','selected signed pre-request SQL','get_verified_user')
  yield emit(binding+'_reason',lambda s:once(s,g,g.replace('tg_user["id"])','tg_user["id"], reason="unavailable")')),binding,'protected','explicit selected signed composite refusal','get_verified_user')
  yield emit(binding+'_strict',lambda s:once(s,g,g+'        raise HTTPException(403, "composite_unsupported")\n'),binding,'legacy','permitted selected signed invoice succeeds','get_verified_user')
  # Keep all other bindings and the downstream predicate intact.
  yield emit(binding+'_wrong_selected_id',lambda s:once(s,g,g.replace('int(request.path_params["order_id"])','int(request.path_params["order_id"])+1')),binding,'protected','selected signed pre-request SQL','get_verified_user')
  yield emit(binding+'_method_omitted',lambda s:once(s,[l for l in s.splitlines(True) if l.startswith('    _require_payment_method_allowed(')][0],''),binding,'legacy','selected signed exact auth membership method dispatch order',name)
  yield emit(binding+'_amount',lambda s:s.replace('order["final_price"]','(order["final_price"]+1)'),binding,'legacy','exact selected signed method validation amount product order',name)
  yield emit(binding+'_method_order',lambda s:once(s,'order=order','order=None'),binding,'legacy','exact selected signed method validation amount product order',name)
  if binding=='card_auto':
   for label,a,b,reason in [('ref','db, "order", order_id, tg_id','db, "order", order_id+1, tg_id','exact selected card reservation arguments'),('actor','order_id, tg_id, order["final_price"]','order_id, tg_id+1, order["final_price"]','exact selected card reservation arguments'),('kind','db, "order", order_id','db, "wallet_topup", order_id','exact selected card reservation arguments')]:
    yield emit(binding+'_'+label,lambda s,a=a,b=b:once(s,a,b),binding,'legacy',reason,name)
  else:
   for label,a,b,reason in [('ref','"order", order_id, order["final_price"]','"order", order_id+1, order["final_price"]','exact selected keyed gateway' if binding in ('extra','custom') else 'exact selected provider'),('actor','db, tenant, tg_id,','db, tenant, tg_id+1,','exact selected signed tenant actor dispatch'),('tenant','db, tenant, tg_id,','db, Tenant(db=db, bot_token=tenant.bot_token, tenant_id="wrong"), tg_id,','exact selected signed tenant actor dispatch')]:
    yield emit(binding+'_'+label,lambda s,a=a,b=b:once(s,a,b),binding,'legacy',reason,name)
   if binding in ('extra','custom'):
    argument='gateway' if binding=='extra' else 'gateway_key'
    yield emit(binding+'_key',lambda s:once(s,'db, tenant, tg_id, '+argument+',','db, tenant, tg_id, "wrong",'),binding,'legacy','exact selected keyed gateway',name)
   else:
    yield emit(binding+'_label',lambda s:once(s,'order_name=order_label','order_name="wrong"'),binding,'legacy','exact selected provider',name)
 # Distinct typed resolver rules are shared, so exercise once with assigned caller.
 for key,a,b,binding in [
  ('new_catalog','db.get_custom_config_product(order["custom_product_id"])','db.get_product(order["custom_product_id"])','crypto'),
  ('custom_catalog','db.get_custom_config_product(target["product_id"])','db.get_product(target["product_id"])','noapay'),
  ('pool_catalog','db.get_product(target["product_id"])','db.get_custom_config_product(target["product_id"])','blupal'),
  ('custom_wrong_target','db.get_custom_config_owned(order["renewal_target_id"], actor)','db.get_custom_config_owned(order["renewal_target_id"]+1, actor)','abangateway'),
  ('pool_wrong_target','db.get_config_by_id(order["renewal_target_id"])','db.get_config_by_id(order["renewal_target_id"]+1)','card_auto'),
  ('custom_target_omitted','rows.append(target)','rows.append(None)','abangateway')]:
  if key=='custom_target_omitted':
   yield emit(key,lambda s:once(s,'        target = db.get_custom_config_owned(order["renewal_target_id"], actor)\n        rows.append(target)\n','        target = db.get_custom_config_owned(order["renewal_target_id"], actor)\n        rows.append(None)\n'),binding,'protected','selected signed pre-request SQL','_p33_selected')
  else:yield emit(key,lambda s,a=a,b=b:once(s,a,b),binding,'protected','selected signed pre-request SQL','_p33_selected')
 yield emit('pool_target_omitted',lambda s:once(s,'            rows.append(target)\n','            rows.append(None)\n'),'card_auto','protected','selected signed pre-request SQL','_p33_selected')
 yield emit('predicate_omitted',lambda s:once(s,'row["service_kind"] == "composite"','row["service_kind"] == "other"'),'crypto','protected','selected signed pre-request SQL','_p33_selected')
 yield emit('foreign_disclosure',lambda s:once(s,'order["user_id"] != actor','False'),'crypto','foreign','foreign order no composite disclosure','_p33_selected')
 yield emit('signature_late',lambda s:once(s,'    result = validate_init_data(x_init_data, tenant.bot_token)','    if request.path_params.get("order_id") and _p33_selected(tenant.db, int(request.path_params["order_id"]), 5101):\n        raise HTTPException(403,"composite_unsupported")\n    result = validate_init_data(x_init_data, tenant.bot_token)'),'crypto','bad_signature','invalid tenant signature','get_verified_user')

 # Positive publication must preserve native fields AND effect order at each binding.
 for binding,(_,name) in BINDINGS.items():
  def late_method(s):
   line,=[l for l in s.splitlines(True) if l.startswith('    _require_payment_method_allowed(')]
   s=once(s,line,'')
   if '    return result' in s:return once(s,'    return result',line+'    return result')
   anchor='    return '+('await ' if binding!='card_auto' else '')
   assert s.count(anchor)==1
   s=once(s,anchor,'    result = '+('await ' if binding!='card_auto' else ''))
   return s+'\n'+line+'    return result\n'
  yield emit(binding+'_dispatch_before_method',late_method,binding,'legacy','selected signed exact auth membership method dispatch order',name)
  def payload(s):
   key='amount_rial' if binding=='card_auto' else 'invoice_url' if binding in ('crypto','custom') else 'payment_url'
   value='0' if binding=='card_auto' else '\"https://wrong.example.invalid\"'
   if '    return result' not in s:
    anchor='    return '+('await ' if binding!='card_auto' else '')
    assert s.count(anchor)==1
    s=once(s,anchor,'    result = '+('await ' if binding!='card_auto' else ''))
    s+='\n    return result\n'
   return once(s,'    return result',f'    result[{key!r}] = {value}\n    return result')
  yield emit(binding+'_returned_payload',payload,binding,'legacy','native selected card payable response' if binding=='card_auto' else 'native selected signed invoice fields and SQL',name)
 for key,a,b,binding in [
  ('custom_other_namespace','db.get_custom_config_owned(order[\"renewal_target_id\"], actor)','db.get_config_by_id(order[\"renewal_target_id\"])','abangateway'),
  ('pool_other_namespace', 'db.get_config_by_id(order["renewal_target_id"])', '(lambda t: dict(t, assigned_user_id=t["user_id"]) if t is not None else None)(db.get_custom_config_owned(order["renewal_target_id"], actor))', 'card_auto')]:
  # Preserve downstream predicate and all other registered bindings.
  yield emit(key,lambda s,a=a,b=b:once(s,a,b),binding,'protected','selected signed pre-request SQL','_p33_selected')
 for field in ('quantity','status'):
  value='2' if field=='quantity' else '\"approved\"'
  line=f'    with db._get_conn() as conn: conn.execute(\"UPDATE orders SET {field}=? WHERE id=?\", ({value}, order_id))\n'
  yield emit('crypto_alter_'+field,lambda s,line=line:once(s,'    order = db.get_order(order_id)',line+'    order = db.get_order(order_id)'),'crypto','legacy','permitted selected signed invoice succeeds' if field=='status' else 'exact selected signed method validation amount product order','api_order_crypto_invoice')
