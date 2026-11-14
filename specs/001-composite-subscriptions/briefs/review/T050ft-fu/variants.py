"""Minimal direct stock database guard reference and independent rule mutations."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('scoped',Path(__file__).parents[1]/'T050dd-de/variants.py');p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
once,change=p.once,p.change
SOURCES=['database.py']
GUARD='''        product = self.get_product(product_id)
        if product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite":
            raise ValueError("Unsupported composite legacy stock database operation")
'''
def variants(db):
    ref=db
    for fn,anchor in [('count_available_configs','        cap ='),('check_low_stock_alert_state','        with self._get_conn()')]:
        ref=change(ref,fn,lambda s:once(s,anchor,GUARD+anchor))
    yield 'reference',ref
    for fn in ['count_available_configs','check_low_stock_alert_state']:
        for name,b,a in [('omit',GUARD,''),('reason','Unsupported composite legacy stock database operation','Unavailable'),('overstrict','product["service_kind"] == "composite"','True')]:
            yield fn+'_'+name,change(ref,fn,lambda s:once(s,b,a))
    edits=[
      ('get_auto_provision_max_qty','cap_clamp','max(0, int(self.get_setting("auto_provision_max_qty", "0") or 0))','int(self.get_setting("auto_provision_max_qty", "0") or 0)'),
      ('get_auto_provision_max_qty','invalid_cap','return 0','return 7'),
      ('count_available_configs','ignore_cap','return cap or AUTO_PROVISION_UNLIMITED_STOCK','return AUTO_PROVISION_UNLIMITED_STOCK'),
      ('count_available_configs','unlimited','return cap or AUTO_PROVISION_UNLIMITED_STOCK','return cap or 99'),
      ('count_available_configs','stock_used','AND is_used=0','AND is_used=1'),
      ('count_available_configs','stock_product','(product_id,)','(product_id+999,)'),
      ('count_available_configs','auto_branch','if prod and prod["is_auto_provision"]:','if prod:'),
      ('check_low_stock_alert_state','equality','stock <= threshold','stock < threshold'),
      ('check_low_stock_alert_state','dedup','stock <= threshold and not already_sent','stock <= threshold'),
      ('check_low_stock_alert_state','latch','SET low_stock_alert_sent=1','SET low_stock_alert_sent=0'),
      ('check_low_stock_alert_state','reset','stock > threshold and already_sent','False'),
      ('check_low_stock_alert_state','reset_equality','stock > threshold and already_sent','stock >= threshold and already_sent'),
      ('check_low_stock_alert_state','reset_write','SET low_stock_alert_sent=0','SET low_stock_alert_sent=1'),
      ('check_low_stock_alert_state','wrong_product','SET low_stock_alert_sent=1 WHERE id=?", (product_id,))','SET low_stock_alert_sent=1 WHERE id=?", (product_id+999,))'),
      ('check_low_stock_alert_state','missing','bool(row["low_stock_alert_sent"]) if row else False','bool(row["low_stock_alert_sent"]) if row else True'),
    ]
    for fn,name,b,a in edits:
        def edit(s):
            assert b in s,(name,b)
            return s.replace(b,a)
        yield name,change(ref,fn,edit)
    fn='check_low_stock_alert_state'
    prewrite = '        with self._get_conn() as conn:\n            conn.execute("UPDATE products SET low_stock_alert_sent=1 WHERE id=?", (product_id,))\n'
    yield 'late_guard',change(ref,fn,lambda s:once(s,GUARD,prewrite+GUARD))
