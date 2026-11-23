"""R02/R03 composition of independently repaired historical references."""
import gets_variants as g
import delete_variants as d
SOURCES=['miniapp/server.py','database.py']
def variants(server,db):
 gr=list(g.variants(server))[0][1]
 ref=next(d.variants(gr,db))
 yield ref
 for name,s in list(g.variants(server))[1:]:
  yield name,next(d.variants(s,db))[1],db
 for name,s,b in list(d.variants(gr,db))[1:]:yield name,s,b
 for entry,fn,obj in [('catalog',g.CAT,'p'),('quote',g.QUOTE,'product'),('overview',g.OVERVIEW,"main_db.get_product(x['product_id'])")]:
  cond=f"({obj}['service_kind'] if {obj} is not None and 'service_kind' in {obj}.keys() else None)"
  yield 'row_regression_'+entry,g.edit(ref[1],fn,cond,obj+".get('service_kind')"),db
 for obj in ['_order','_product']:
  cond=f"({obj}['service_kind'] if {obj} is not None and 'service_kind' in {obj}.keys() else None)"
  yield 'row_regression_'+obj,d.edit(ref[1],d.FN,cond,f"({obj} or {{}}).get('service_kind')"),db
