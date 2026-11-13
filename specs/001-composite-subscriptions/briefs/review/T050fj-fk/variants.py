"""Review-only wallet checkout guard and independent behavioral mutations."""
import ast

def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b))
    return s.replace(b,a)

def change(s,name,fn):
    n=next(n for n in ast.parse(s).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name)
    lines=s.splitlines(True);return ''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:])

SOURCES=['miniapp/server.py','stock_alerts.py','database.py']
GUARD='''    if "service_kind" in product.keys() and product["service_kind"] == "composite":
        raise HTTPException(403, "composite_unsupported")
'''

def variants(web,stock,db):
    anchor='    if product["is_auto_provision"]:'
    def early(s):return s.replace(anchor,GUARD+anchor,1)
    ref=change(web,'api_create_order',early)
    yield 'reference',ref,stock,db
    for name,b,a in [('omit',GUARD,''),('overstrict','if "service_kind" in product.keys() and product["service_kind"] == "composite":','if True:'),('absent','"service_kind" in product.keys() and product["service_kind"] == "composite"','"service_kind" not in product.keys() or product["service_kind"] == "composite"'),('reason','composite_unsupported','unsupported'),('leak','"composite_unsupported"','"composite_unsupported "+product["name"]')]:
        yield 'guard_'+name,change(ref,'api_create_order',lambda s:once(s,b,a)),stock,db
    yield 'late_guard',change(ref,'api_create_order',lambda s:once(once(s,GUARD,''),'    order_id = db.create_order(',GUARD+'    order_id = db.create_order(')),stock,db
    for name,b,a in [('skip_alert','await check_and_notify_low_stock(_send_admin_msg, db, body.product_id)','pass'),('wrong_alert','await check_and_notify_low_stock(_send_admin_msg, db, body.product_id)','await check_and_notify_low_stock(_send_admin_msg, db, body.product_id+999)'),('skip_approve','db.approve_order(order_id, [r["id"] for r in results])','db.get_order(order_id)'),('reward_base','order["final_price"] or total_price','1'),('quantity','db.take_unused_configs(body.product_id, tg_id, quantity)','db.take_unused_configs(body.product_id, tg_id, 1)'),('owner','db.take_unused_configs(body.product_id, tg_id, quantity)','db.take_unused_configs(body.product_id, 5102, quantity)'),('wrong_recipient','"chat_id": admin_id','"chat_id": 5101'),('links','links = [c["link"] for c in configs]','links = [c["link"] for c in configs[:1]]')]:
        yield name,change(ref,'api_create_order',lambda s:s.replace(b,a) if name=='reward_base' and s.count(b)==2 else once(s,b,a)),stock,db
    for name,b,a in [('preflight','except Exception:\n        return','except Exception:\n        raise'),('send_isolation','logger.warning("ارسال','return; logger.warning("ارسال')]:
        yield name,ref,change(stock,'check_and_notify_low_stock',lambda s:once(s,b,a)),db
    yield 'wrong_debit',change(ref,'api_create_order',lambda s:once(s,'db.add_wallet_credit(tg_id, -wallet_used)','db.add_wallet_credit(tg_id, -1)')),stock,db
    yield 'skip_reject',change(ref,'api_create_order',lambda s:once(s,'        db.reject_order(order_id)\n        raise HTTPException(status_code=500','        db.get_order(order_id)\n        raise HTTPException(status_code=500')),stock,db
    # The checker is a method, locate class member with AST.
    def method(s,fn):
        lines=s.splitlines(True);n=next(n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.FunctionDef) and n.name=='check_low_stock_alert_state')
        return ''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:])
    for name,b,a in [('equality','stock <= threshold','stock < threshold'),('repeat_latch','stock <= threshold and not already_sent','stock <= threshold'),('latch','SET low_stock_alert_sent=1','SET low_stock_alert_sent=0'),('reset','SET low_stock_alert_sent=0','SET low_stock_alert_sent=1')]:
        yield name,ref,stock,method(db,lambda s:once(s,b,a))
