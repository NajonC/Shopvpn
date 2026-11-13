"""Minimal generic completion guard plus independent caller/helper mutations."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('wallet_variants',Path(__file__).parents[1]/'T050fj-fk/variants.py');prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
once,change=prior.once,prior.change
SOURCES=['miniapp/server.py','stock_alerts.py','database.py']
GUARD='''    product_guard = db.get_product(order["product_id"])
    def marked(row):
        return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
    if marked(order) or marked(product_guard):
        raise HTTPException(403,"composite_unsupported")
'''

def variants(web,stock,db):
    entry='_complete_generic_gateway_payment'
    ref=change(web,entry,lambda s:once(s,'    if order["is_renewal"]:',GUARD+'    if order["is_renewal"]:'))
    yield 'reference',ref,stock,db
    for name,b,a in [('omit',GUARD,''),('order','marked(order) or marked(product_guard)','marked(product_guard)'),('product','marked(order) or marked(product_guard)','marked(order)'),('overstrict','if marked(order) or marked(product_guard):','if True:'),('absent','"service_kind" in row.keys() and row["service_kind"] == "composite"','("service_kind" not in row.keys() or row["service_kind"] == "composite")'),('legacy','row["service_kind"] == "composite"','row["service_kind"] in {"composite","legacy"}'),('reason','composite_unsupported','unsupported'),('leak','"composite_unsupported"','"composite_unsupported "+product_guard["name"]')]:
        yield 'guard_'+name,change(ref,entry,lambda s:once(s,b,a)),stock,db
    def late(s):
        s=once(s,GUARD,'');pos=s.rindex('    results = db.take_unused_configs(');return s[:pos]+GUARD+s[pos:]
    yield 'late_claim_guard',change(ref,entry,late),stock,db
    def tail(s,fn):
        pos=s.rindex('    if not db.claim_order(order_id):');return s[:pos]+fn(s[pos:])
    alert='        await check_and_notify_low_stock(_notify, db, order["product_id"])\n'
    for name,b,a in [('skip_alert',alert,'        pass\n'),('wrong_alert',alert,'        await check_and_notify_low_stock(_notify, db, order["product_id"]+999)\n'),('skip_approve','db.approve_order(order_id, [r["id"] for r in results])','db.get_order(order_id)'),('reward_base','order["final_price"] or (product["price"] if product else 0)','invoice["amount_toman"]'),('quantity','db.take_unused_configs(order["product_id"], order["user_id"], quantity)','db.take_unused_configs(order["product_id"], order["user_id"], 1)'),('owner','db.take_unused_configs(order["product_id"], order["user_id"], quantity)','db.take_unused_configs(order["product_id"], invoice["user_id"], quantity)'),('summary_price','final_price=order["final_price"]','final_price=invoice["amount_toman"]'),('delivery_owner','            order["user_id"], product["name"]','            invoice["user_id"], product["name"]'),('delivery_links','[r["link"] for r in results]','[r["link"] for r in results[:1]]')]:
        yield name,change(ref,entry,lambda s:tail(s,lambda t:once(t,b,a))),stock,db
    def omit_task(t):
        start=t.index('        asyncio.create_task(deliver_config_to_user_web(');end=t.index(alert,start);return t[:start]+t[end:]
    yield 'skip_delivery',change(ref,entry,lambda s:tail(s,omit_task)),stock,db
    def early_alert(t):
        t=once(t,alert,'');anchor='        asyncio.create_task(deliver_config_to_user_web(';return once(t,anchor,alert+anchor)
    yield 'alert_before_delivery_schedule',change(ref,entry,lambda s:tail(s,early_alert)),stock,db
    notify='        await _notify(order["user_id"], f"✅ پرداخت تایید شد!\\n📦 محصول: {product[\'name\'] if product else \'\'}")'
    yield 'skip_notify',change(ref,entry,lambda s:tail(s,lambda t:once(t,notify,'        pass'))),stock,db
    yield 'repeat_status',change(ref,entry,lambda s:once(s,'if not order or order["status"] != "pending":','if not order:')),stock,db
    yield 'wrong_notify_recipient',change(ref,entry,lambda s:once(s,'"chat_id": chat_id','"chat_id": 9999')),stock,db
    for name,b,a in [('preflight','except Exception:\n        return','except Exception:\n        raise'),('send_isolation','logger.warning("ارسال','return; logger.warning("ارسال')]:
        yield name,ref,change(stock,'check_and_notify_low_stock',lambda s:once(s,b,a)),db
    no_notify_catch=change(ref,entry,lambda s:once(s,'        except Exception:\n            pass','        except Exception:\n            raise'))
    yield 'notify_isolation',no_notify_catch,stock,db
    yield 'coupled_send_isolation',no_notify_catch,change(stock,'check_and_notify_low_stock',lambda s:once(s,'logger.warning("ارسال','return; logger.warning("ارسال')),db
    # Preserve caller source unchanged while reusing exact SQL mutants from fj/fk.
    for name,_,st,d in prior.variants(web,stock,db):
        if name in {'equality','repeat_latch','latch','reset'}:yield name,ref,st,d
