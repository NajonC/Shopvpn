"""R06/R07 validated owner-scoped signed preflight, scratch only."""
import ast
SOURCES=['miniapp/server.py']
CAT='api_catalog';QUOTE='api_tier_quote';OVER='api_reseller_overview';AUTH='get_verified_user'
def edit(s,fn,old,new):
 nodes=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(nodes)==1
 n=nodes[0];lines=s.splitlines(True);body=''.join(lines[n.lineno-1:n.end_lineno]);assert body.count(old)==1,(fn,old,body.count(old))
 return ''.join(lines[:n.lineno-1])+body.replace(old,new,1)+''.join(lines[n.end_lineno:])
def kind(obj):return f"({obj}['service_kind'] if {obj} is not None and 'service_kind' in {obj}.keys() else None)"
SELECT='''    operation = getattr(request.scope.get('endpoint'), '__name__', '')
'''
CAT_SELECT='''        selected = [p for category in tenant.db.get_categories(active_only=True) for p in tenant.db.get_products(category['id'], active_only=True)]
'''
QUOTE_SELECT='''        try:
            selected_id = int(request.query_params.get('product_id', ''))
        except (ValueError, TypeError):
            selected_id = None
        selected = [tenant.db.get_product(selected_id)] if selected_id is not None else []
'''
OVER_SELECT='''        rb = main_db.get_reseller_bot_by_slug(tenant.tenant_id)
        if not rb and str(tenant.tenant_id).isdigit():
            rb = main_db.get_reseller_bot(int(tenant.tenant_id))
        if rb and int(rb['owner_telegram_id']) == tg_user['id']:
            supply = main_db.get_reseller_supply(tg_user['id'])
            if supply['model'] == 'fixed_product':
                configured = main_db.get_product(supply['product_id']) if supply['product_id'] is not None else None
                inventory = main_db.get_reseller_product_inventory(tg_user['id'])
                selected = [configured] + [main_db.get_product(x['product_id']) for x in inventory if int(x['qty_remaining'] or 0) > 0]
            else:
                selected = []
        else:
            selected = []
'''
PRED=kind('record')+" == 'composite'"
def guard(indent='        '):
 return indent+'if any('+PRED+' for record in selected):\n'+indent+"    raise HTTPException(403, 'composite_unsupported')\n"
BLOCKS={CAT:"    if operation == 'api_catalog':\n"+CAT_SELECT+guard(),QUOTE:"    if operation == 'api_tier_quote':\n"+QUOTE_SELECT+guard(),OVER:"    if operation == 'api_reseller_overview' and tenant.tenant_id:\n"+OVER_SELECT+guard()}
USER='    tg_user = result["user"]\n'
UPSERT='        tenant.db.add_or_update_user(tg_user["id"], tg_user.get("username"), tg_user.get("first_name"))\n'
def variants(source):
 signature='def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):'
 ref=edit(source,AUTH,signature,'def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):')
 ref=edit(ref,AUTH,USER,USER+SELECT+''.join(BLOCKS.values()))
 yield 'reference',ref
 for entry,fn in [('catalog',CAT),('quote',QUOTE),('overview',OVER)]:
  block=BLOCKS[fn]
  yield entry+'_omit',edit(ref,AUTH,block,'')
  # Same explicit 403; auth has already committed. Keep guard outside the
  # production try/except, which deliberately catches auth-upsert exceptions.
  x=edit(ref,AUTH,block,'')
  anchor='    return tg_user["id"], tenant.db, tenant\n'
  yield entry+'_postupsert',edit(x,AUTH,anchor,block+anchor)
  yield entry+'_reason',edit(ref,AUTH,block,block.replace("'composite_unsupported'","'unsupported'"))
  # Permit auth and the first route business effect, then refuse before result.
  x=edit(ref,AUTH,block,'')
  if fn==CAT:
   anchor='        result.append({\n';late="        if any("+kind('p')+" == 'composite' for p in products):\n            raise HTTPException(403, 'composite_unsupported')\n"
   x=edit(x,CAT,anchor,late+anchor)
  elif fn==QUOTE:
   anchor='    return db.get_tier_price_info(tg_id, product["price"], max(1, quantity))'
   x=edit(x,QUOTE,anchor,'    value = db.get_tier_price_info(tg_id, product["price"], max(1, quantity))\n    if '+kind('product')+" == 'composite':\n        raise HTTPException(403, 'composite_unsupported')\n    return value")
  else:
   anchor='        return {\n';late="        _export = "+EXPR+'\n'+"        if "+kind("main_db.get_product(supply['product_id'])")+" == 'composite':\n            raise HTTPException(403, 'composite_unsupported')\n"
   x=edit(x,OVER,anchor,late+anchor)
  yield entry+'_late_business',x
  for mode,extra in [('legacy',kind('record')+" == 'legacy'"),('missing',"record is not None and 'service_kind' not in record.keys()")]:
   yield entry+'_strict_'+mode,edit(ref,AUTH,block,block.replace(PRED,'('+PRED+') or ('+extra+')'))
  # Broad unrelated selection must fail inactive category/foreign-owner controls.
  if fn==OVER:extra="any("+kind("main_db.get_product(p['id'])")+" == 'composite' for p in main_db.get_all_products())"
  else:extra="any("+kind("tenant.db.get_product(p['id'])")+" == 'composite' for p in tenant.db.get_all_products())"
  yield entry+'_strict_unrelated',edit(ref,AUTH,block,block.replace('if any('+PRED+' for record in selected):','if any('+PRED+' for record in selected) or '+extra+':'))
 # Independently incomplete selectors and earlier stock effect despite same 403.
 yield 'catalog_first_category_only',edit(ref,AUTH,CAT_SELECT,CAT_SELECT.replace('get_categories(active_only=True)','get_categories(active_only=True)[:1]'))
 yield 'catalog_stock_before_preflight',edit(ref,AUTH,CAT_SELECT,CAT_SELECT+"        for p in selected:\n            tenant.db.count_available_configs(p['id'])\n")
 yield 'overview_positive_inventory_only',edit(ref,AUTH,'selected = [configured] + [','selected = [')
 yield 'overview_foreign_owner_leak',edit(ref,AUTH,BLOCKS[OVER],BLOCKS[OVER].replace("if rb and int(rb['owner_telegram_id']) == tg_user['id']:","if rb:").replace("get_reseller_supply(tg_user['id'])","get_reseller_supply(int(rb['owner_telegram_id']))"))
 # Exact historical permitted branch output/arguments; all admission stays intact.
 for name,fn,old,new in [
 ('catalog_stock_target',CAT,'db.count_available_configs(p["id"])','db.count_available_configs(999)'),
 ('catalog_id',CAT,'"id": p["id"]','"id": 999'),
 ('catalog_name',CAT,'"name": p["name"]','"name": "wrong"'),
 ('catalog_price',CAT,'"price": p["price"]','"price": p["price"] + 1'),
 ('catalog_description',CAT,'"description": p["description"]','"description": "wrong"'),
 ('catalog_auto',CAT,'bool(p["is_auto_provision"])','False'),
 ('quote_quantity',QUOTE,'max(1, quantity)','1'),
 ('quote_price',QUOTE,'product["price"]','product["price"] + 1'),
 ('quote_actor',QUOTE,'db.get_tier_price_info(tg_id,','db.get_tier_price_info(5002,'),
 ('overview_id',OVER,'"product_id": int(x["product_id"])','"product_id": 999'),
 ('overview_name',OVER,'"name": x["name"]','"name": "wrong"'),
 ('overview_quantity',OVER,'"qty": int(x["qty_remaining"] or 0)','"qty": int(x["qty_remaining"] or 0) + 1'),
 ('overview_owner',OVER,'main_db.get_reseller_product_inventory(tg_id)','main_db.get_reseller_product_inventory(5002)'),
 ('overview_supply',OVER,'"fixed_product_id": supply["product_id"]','"fixed_product_id": 999'),
 ('overview_sales',OVER,'"paid_orders": int(revenue.get("paid_orders", 0) or 0)','"paid_orders": 99'),
 ('overview_credit',OVER,'"credit_gb": int(main_db.get_reseller_credit(tg_id) or 0)','"credit_gb": 99'),
 ('overview_log',OVER,'"credit_log": [dict(x) for x in credit_log]','"credit_log": []'),
 ]:yield name,edit(ref,fn,old,new)
 # Preserve auth's exact actor/arguments and DB even if the business payload fits.
 yield 'auth_wrong_username',edit(ref,AUTH,'tg_user.get("username")','"wrong"')
 yield 'auth_wrong_db',edit(ref,AUTH,'tenant.db.add_or_update_user','main_db.add_or_update_user')

EXPR='[{"product_id": int(x["product_id"]), "qty": int(x["qty_remaining"] or 0), "name": x["name"]} for x in inventory if int(x["qty_remaining"] or 0) > 0]'
