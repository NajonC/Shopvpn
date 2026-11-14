"""Independent custom-renewal admission, remote/local effects and recovery mutations."""
import importlib.util
from pathlib import Path
_spec=importlib.util.spec_from_file_location('stock_variants',Path(__file__).resolve().parent.parent/'T050gp-gq/variants.py')
_mod=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_mod)
once,change=_mod.once,_mod.change
SOURCES=['miniapp/server.py','renewal_engine.py','database.py']
GUARD='''    selected_invoice = db.get_crypto_invoice_by_txn(txn_id)
    if selected_invoice and selected_invoice["kind"] == "order":
        selected_order = db.get_order(selected_invoice["ref_id"])
        selected_target = db.get_custom_config_owned(selected_order["renewal_target_id"], selected_order["user_id"]) if selected_order and selected_order["is_renewal"] and selected_order["renewal_target_kind"] == "custom" else None
        for selected in (selected_order, selected_target):
            if selected and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
                raise HTTPException(403, "composite_unsupported")
'''
def variants(web,engine,db):
    entry='api_plisio_webhook';log='    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,'
    ref=change(web,entry,lambda s:once(s,log,GUARD+'\n'+log))
    yield 'reference',ref,engine,db
    for name,b,a in [('omit',GUARD,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_target)','(selected_target,)'),('target','(selected_order, selected_target)','(selected_order,)'),('overstrict','selected["service_kind"] == "composite"','selected is not None'),('repeat','if invoice["status"] == "completed":','if False:')]:
        yield name,change(ref,entry,lambda s:once(s,b,a)),engine,db
    anchor='    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)'
    yield 'late',change(ref,entry,lambda s:once(once(s,GUARD,''),anchor,anchor+'\n'+GUARD)),engine,db
    def renewal(s,fn):
        start=s.index('            if order["is_renewal"]:');end=s.index('            product = db.get_product',start)
        return s[:start]+fn(s[start:end])+s[end:]
    for name,b,a in [('claim','if not db.claim_order(order_id):','if False:'),('approve','db.approve_renewal_order(order_id)','pass'),('release','db.release_order_claim(order_id)','pass'),('admins','admin_ids = db.list_admins()','admin_ids = []'),('recipient','"chat_id": order["user_id"]','"chat_id": invoice["user_id"]'),('delivery','"text": result_text','"text": "wrong"'),('skip_engine','result_text = await execute_renewal(db, order)','result_text = "wrong"'),('unexpected','except Exception:\n                    logging.exception','except ValueError:\n                    logging.exception'),('typed','except RenewalError as e:','except ValueError as e:')]:
        def apply(t):
            assert b in t,b
            return t.replace(b,a) if name in {'release','admins'} else once(t,b,a)
        yield name,change(ref,entry,lambda s:renewal(s,apply)),engine,db
    for name,b,a in [('days','add_days = order["renewal_add_days"] or 0','add_days = 0'),('volume','add_volume = order["renewal_add_volume_gb"] or 0','add_volume = 1'),('owner','get_custom_config_owned(target_id, order["user_id"])','get_custom_config_owned(target_id, 9999)'),('inactive','if not server or not server["is_active"]:','if not server:'),('reset','reset_usage=(mode == "full")','reset_usage=False'),('preserve','preserve_remaining=(mode == "full")','preserve_remaining=False'),('readback','set_volume_gb = usage["data_limit_bytes"] / (1024 ** 3)','set_volume_gb = 20'),('readback_partial','if mode == "full" and add_volume:','if add_volume:'),('skip_local','db.apply_custom_config_renewal(','ignore_local(')]:
        if name=='skip_local':
            # Valid executable no-op, not an undefined-symbol mutation.
            changed=once(engine,b,'(lambda *a, **kw: None)(')
        else:changed=once(engine,b,a)
        yield name,ref,changed,db
    def local(s,fn):
        start=s.index('    def apply_custom_config_renewal(');end=s.index('    def extend_pool_config_expiry(',start)
        return s[:start]+fn(s[start:end])+s[end:]
    for name,b,a in [('local_expiry','if current_dt > now:','if False:'),('local_volume','new_volume = set_volume_gb','new_volume = 20'),('local_duration','(row["duration_days"] or 0) + add_days','add_days'),('history','self.add_custom_config_history(','(lambda *a, **kw: None)(')]:
        yield name,ref,engine,local(db,lambda s:once(s,b,a))
    b='SELECT * FROM custom_configs WHERE id=? AND user_id=?'
    start=db.index('    def get_custom_config_owned(');end=db.index('    def get_custom_config_by_id(',start)
    yield 'sql_owner',ref,engine,db[:start]+once(db[start:end],b,'SELECT * FROM custom_configs WHERE id=? AND ? IS NOT NULL')+db[end:]
