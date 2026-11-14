"""Audited Plisio pool renewal guard and independent effect mutations."""
import importlib.util
from pathlib import Path
_spec=importlib.util.spec_from_file_location('stock_variants',Path(__file__).resolve().parent.parent/'T050gp-gq/variants.py')
_mod=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_mod)
once,change=_mod.once,_mod.change
SOURCES=['miniapp/server.py','renewal_engine.py','database.py']
GUARD='''    selected_invoice = db.get_crypto_invoice_by_txn(txn_id)
    if selected_invoice and selected_invoice["kind"] == "order":
        selected_order = db.get_order(selected_invoice["ref_id"])
        selected_target = db.get_config_by_id(selected_order["renewal_target_id"]) if selected_order and selected_order["is_renewal"] and selected_order["renewal_target_kind"] == "config" else None
        selected_product = db.get_product(selected_target["product_id"]) if selected_target else None
        for selected in (selected_order, selected_target, selected_product):
            if selected and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
                raise HTTPException(403, "composite_unsupported")
'''
def variants(web,engine,db):
    entry='api_plisio_webhook';log='    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,'
    ref=change(web,entry,lambda s:once(s,log,GUARD+'\n'+log))
    yield 'reference',ref,engine,db
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_target, selected_product)','(selected_target, selected_product)'),('target','(selected_order, selected_target, selected_product)','(selected_order, selected_product)'),('product','(selected_order, selected_target, selected_product)','(selected_order, selected_target)'),('overstrict','selected["service_kind"] == "composite"','selected is not None'),('repeat','if invoice["status"] == "completed":','if False:')]:
        yield name,change(ref,entry,lambda s:once(s,b,a)),engine,db
    anchor='    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)'
    yield 'late',change(ref,entry,lambda s:once(once(s,GUARD,''),anchor,anchor+'\n'+GUARD)),engine,db
    def renewal(s,fn):
        start=s.index('            if order["is_renewal"]:');end=s.index('            product = db.get_product',start)
        return s[:start]+fn(s[start:end])+s[end:]
    for name,b,a in [('claim','if not db.claim_order(order_id):','if False:'),('approve','db.approve_renewal_order(order_id)','pass'),('release','db.release_order_claim(order_id)','pass'),('admins','admin_ids = db.list_admins()','admin_ids = []'),('recipient','"chat_id": order["user_id"]','"chat_id": invoice["user_id"]'),('delivery','"text": result_text','"text": "wrong"'),('skip_engine','result_text = await execute_renewal(db, order)','result_text = "wrong"'),('unexpected','except Exception:\n                    logging.exception','except ValueError:\n                    logging.exception'),('typed','except RenewalError as e:','except ValueError as e:')]:
        # release/admin occur in both error handlers; same semantic rule changed together.
        def apply(t):
            assert b in t,b
            return t.replace(b,a) if name in {'release','admins'} else once(t,b,a)
        yield name,change(ref,entry,lambda s:renewal(s,apply)),engine,db
    for name,b,a in [('days','add_days = order["renewal_add_days"] or 0','add_days = 0'),('owner','extend_pool_config_expiry(target_id, order["user_id"], add_days)','extend_pool_config_expiry(target_id, 9999, add_days)'),('missing','if not new_expiry:','if False:')]:
        yield name,ref,once(engine,b,a),db
    # Restrict local SQL mutations to the real pool method (not unrelated aliases).
    def pool(s,fn):
        start=s.index('    def extend_pool_config_expiry(');end=s.index('    def is_custom_username_taken(',start)
        return s[:start]+fn(s[start:end])+s[end:]
    for name,b,a in [('sql_owner','id=? AND assigned_user_id=?','id=? AND ? IS NOT NULL'),('expiry_base','if current_dt > now:','if False:'),('expiry_days','base + timedelta(days=add_days)','base + timedelta(days=1)')]:
        yield name,ref,engine,pool(db,lambda s:once(s,b,a))
