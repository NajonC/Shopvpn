"""C17/C18 source-only minimal actual-caller admission references."""
import ast
SOURCES=['miniapp/server.py']
def edit(s,fn,old,new):
 n=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(n)==1
 n=n[0];lines=s.splitlines(True);b=''.join(lines[n.lineno-1:n.end_lineno]);assert b.count(old)==1,(fn,old,b.count(old))
 return ''.join(lines[:n.lineno-1])+b.replace(old,new,1)+''.join(lines[n.end_lineno:])
CAT='api_catalog';QUOTE='api_tier_quote';OVERVIEW='api_reseller_overview'
EXPR='[{"product_id": int(x["product_id"]), "qty": int(x["qty_remaining"] or 0), "name": x["name"]} for x in inventory if int(x["qty_remaining"] or 0) > 0]'
CATG='''        if any((p['service_kind'] if p is not None and 'service_kind' in p.keys() else None) == 'composite' for p in products):
            raise HTTPException(403, 'composite_unsupported')
'''
QUOTEG='''    if (product['service_kind'] if product is not None and 'service_kind' in product.keys() else None) == 'composite':
        raise HTTPException(403, 'composite_unsupported')
'''
OVERG='''        if supply['model'] == 'fixed_product' and any(int(x['qty_remaining'] or 0) > 0 and (main_db.get_product(x['product_id'])['service_kind'] if main_db.get_product(x['product_id']) is not None and 'service_kind' in main_db.get_product(x['product_id']).keys() else None) == 'composite' for x in inventory):
            raise HTTPException(403, 'composite_unsupported')
'''
def variants(source):
 cat_anchor='        result.append({\n';quote_anchor='    return db.get_tier_price_info(tg_id, product["price"], max(1, quantity))\n'
 export='        _inventory_export = '+EXPR+'\n';over_anchor='        return {\n'
 ref=edit(source,CAT,cat_anchor,CATG+cat_anchor);ref=edit(ref,QUOTE,quote_anchor,QUOTEG+quote_anchor)
 ref=edit(ref,OVERVIEW,'"inventory": '+EXPR,'"inventory": _inventory_export');ref=edit(ref,OVERVIEW,over_anchor,OVERG+export+over_anchor)
 yield 'reference',ref
 for entry,fn,g,anchor in [('catalog',CAT,CATG,cat_anchor),('quote',QUOTE,QUOTEG,quote_anchor),('overview',OVERVIEW,OVERG,export)]:
  yield entry+'_omit',edit(ref,fn,g,'')
  x=edit(ref,fn,g,'')
  if entry=='catalog':late='        })\n';replacement=late+g
  elif entry=='quote':late=anchor;replacement='    _late_quote = db.get_tier_price_info(tg_id, product["price"], max(1, quantity))\n'+g+'    return _late_quote\n'
  else:late=export;replacement=export+g
  yield entry+'_late',edit(x,fn,late,replacement)
  yield entry+'_reason',edit(ref,fn,"'composite_unsupported'","'unsupported'")
  cond={CAT:"(p['service_kind'] if p is not None and 'service_kind' in p.keys() else None) == 'composite'",QUOTE:"(product['service_kind'] if product is not None and 'service_kind' in product.keys() else None) == 'composite'",OVERVIEW:"(main_db.get_product(x['product_id'])['service_kind'] if main_db.get_product(x['product_id']) is not None and 'service_kind' in main_db.get_product(x['product_id']).keys() else None) == 'composite'"}[fn]
  obj={CAT:'p',QUOTE:'product',OVERVIEW:"main_db.get_product(x['product_id'])"}[fn]
  for marker in ['legacy','missing','unrelated']:
   extra=f"{obj}.get('service_kind') == 'legacy'" if marker=='legacy' else f"'service_kind' not in {obj}.keys()"
   if marker=='unrelated':extra="any((db.get_product(_p['id'])['service_kind'] if db.get_product(_p['id']) is not None and 'service_kind' in db.get_product(_p['id']).keys() else None) == 'composite' for _p in db.get_all_products())" if fn!=OVERVIEW else "any(main_(db.get_product(_p['id'])['service_kind'] if db.get_product(_p['id']) is not None and 'service_kind' in db.get_product(_p['id']).keys() else None) == 'composite' for _p in main_db.get_all_products())"
   yield entry+'_strict_'+marker,edit(ref,fn,cond,'('+cond+') or ('+extra+')')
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
 ('overview_id',OVERVIEW,'"product_id": int(x["product_id"])','"product_id": 999'),
 ('overview_name',OVERVIEW,'"name": x["name"]','"name": "wrong"'),
 ('overview_quantity',OVERVIEW,'"qty": int(x["qty_remaining"] or 0)','"qty": int(x["qty_remaining"] or 0) + 1'),
 ('overview_owner',OVERVIEW,'main_db.get_reseller_product_inventory(tg_id)','main_db.get_reseller_product_inventory(5002)'),
 ('overview_supply',OVERVIEW,'"fixed_product_id": supply["product_id"]','"fixed_product_id": 999'),
 ('overview_sales',OVERVIEW,'"paid_orders": int(revenue.get("paid_orders", 0) or 0)','"paid_orders": 99'),
 ('overview_credit',OVERVIEW,'"credit_gb": int(main_db.get_reseller_credit(tg_id) or 0)','"credit_gb": 99'),
 ('overview_log',OVERVIEW,'"credit_log": [dict(x) for x in credit_log]','"credit_log": []'),
 ]:yield name,edit(ref,fn,old,new)
