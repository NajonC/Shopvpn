"""Minimal selected legacy STOCK admission reference and independent mutations."""
import importlib.util
from pathlib import Path
BASE=Path(__file__).parents[1]
def load(name):
    spec=importlib.util.spec_from_file_location(name,BASE/name/'variants.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
old=load('T050bf-bg'); scoped=load('T050dd-de')
once,change=scoped.once,scoped.change
SOURCES=['abangateway_payment.py','database.py','stock_alerts.py']
def variants(*texts):
    ref=dict(zip(SOURCES,texts))
    anchor='    if order["status"] != "pending":'
    ref[SOURCES[0]]=once(ref[SOURCES[0]],anchor,old.GUARD+anchor)
    yield 'reference',*(ref[n] for n in SOURCES)
    guard_edits=[('guard_order','composite(order) or composite(catalog_product)','composite(catalog_product)'),('guard_product','composite(order) or composite(catalog_product)','composite(order)'),('reason','Unsupported composite legacy stock fulfillment','Unavailable'),('early_claim','    def composite(row):','    db.claim_order(order_id)\n    def composite(row):'),('overstrict','composite(order) or composite(catalog_product)','True'),('repeat',anchor,'    if False:'),('quantity','quantity = order["quantity"] or 1','quantity = 1'),('owner','db.take_unused_configs(order["product_id"], order["user_id"], quantity)','db.take_unused_configs(order["product_id"], 9001, quantity)'),('approval','            db.approve_order(order_id, [r["id"] for r in results])','            pass'),('reward','order["base_price"])','order["final_price"])'),('price','links, final_price=order["final_price"],','links, final_price=0,')]
    for name,b,a in guard_edits:
        mut=dict(ref);mut[SOURCES[0]]=once(ref[SOURCES[0]],b,a)
        yield name,*(mut[n] for n in SOURCES)
    edits=[
      ('database.py','check_low_stock_alert_state','boundary','stock <= threshold','stock < threshold'),
      ('database.py','check_low_stock_alert_state','dedup','stock <= threshold and not already_sent','stock <= threshold'),
      ('database.py','check_low_stock_alert_state','save_latch','SET low_stock_alert_sent=1','SET low_stock_alert_sent=0'),
      ('database.py','check_low_stock_alert_state','reset','stock > threshold and already_sent','False'),
      ('database.py','check_low_stock_alert_state','reset_boundary','stock > threshold and already_sent','stock >= threshold and already_sent'),
      ('database.py','check_low_stock_alert_state','wrong_product','SET low_stock_alert_sent=1 WHERE id=?", (product_id,))','SET low_stock_alert_sent=1 WHERE id=?", (product_id+999,))'),
      ('stock_alerts.py','check_and_notify_low_stock','count','count_available_configs(product_id)','count_available_configs(product_id+999)'),
      ('stock_alerts.py','check_and_notify_low_stock','fallback','or 3','or 1'),
      ('stock_alerts.py','check_and_notify_low_stock','threshold','int(db.get_setting("low_stock_threshold", "3") or 3)','1'),
      ('stock_alerts.py','check_and_notify_low_stock','no_alert','if not should_alert:','if True:'),
      ('stock_alerts.py','check_and_notify_low_stock','name','product["name"] if product else "نامشخص"','"wrong"'),
      ('stock_alerts.py','check_and_notify_low_stock','text','آستانه‌ی هشدار: {threshold}','آستانه‌ی هشدار: 999'),
      ('stock_alerts.py','check_and_notify_low_stock','recipient','send_fn(admin_id, text)','send_fn(admin_id+999, text)'),
      ('stock_alerts.py','check_and_notify_low_stock','omit_send','await send_fn(admin_id, text)','pass'),
      ('stock_alerts.py','check_and_notify_low_stock','isolation','logger.warning(', 'raise RuntimeError("synthetic alert fault"); logger.warning('),
      ('stock_alerts.py','check_and_notify_low_stock','return_after_failure','logger.warning(', 'return; logger.warning('),
      ('stock_alerts.py','check_and_notify_low_stock','preflight_swallow','except Exception:\n        return','except Exception:\n        raise'),
      ('abangateway_payment.py','finalize_paid_order','omit_alert','await check_and_notify_low_stock(bot.send_message, db, order["product_id"])','pass'),
    ]
    for file,fn,name,b,a in edits:
        mutated=dict(ref);mutated[file]=change(ref[file],fn,lambda s:once(s,b,a))
        yield name,*(mutated[n] for n in SOURCES)
