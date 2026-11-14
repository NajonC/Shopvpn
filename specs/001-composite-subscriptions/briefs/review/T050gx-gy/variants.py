"""Selected independent DIRECT caller and actual provider/SQL critical rules."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('stock_variants',Path(__file__).resolve().parent.parent/'T050gp-gq/variants.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
once,change=mod.once,mod.change
SOURCES=['miniapp/server.py','direct_panel_provision.py']
def variants(web,direct):
 entry='api_plisio_webhook';anchor='    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,'
 guard='    invoice = db.get_crypto_invoice_by_txn(txn_id)\n'+mod.GUARD.replace('if invoice["kind"]','if invoice and invoice["kind"]')
 ref=change(web,entry,lambda s:once(s,anchor,guard+'\n'+anchor))
 yield 'reference',ref,direct
 for name,b,a in [('omit',guard,''),('reason','composite_unsupported','unsupported'),('order','(selected_order, selected_product)','(selected_product,)'),('product','(selected_order, selected_product)','(selected_order,)'),('overstrict','selected["service_kind"] == "composite"','selected is not None'),('repeat','if invoice["status"] == "completed":','if False:')]:
  yield name,change(ref,entry,lambda s:once(s,b,a)),direct
 late='    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)'
 yield 'late',change(ref,entry,lambda s:once(once(s,guard,''),late,late+'\n'+guard)),direct
 def block(s,fn):
  start=s.index('            if product and product["is_auto_provision"]:');end=s.index('            if not db.claim_order(order_id):',start+100)
  # End after AUTO return, immediately before STOCK claim.
  end=s.index('            if not db.claim_order(order_id):',s.index('                return {"status": "ok"}',s.index('asyncio.create_task(deliver_config_to_user_web(',start)))
  return s[:start]+fn(s[start:end])+s[end:]
 for name,b,a in [('claim','if not db.claim_order(order_id):','if False:'),('quantity','quantity = order["quantity"] or 1','quantity = 1'),('approve','db.approve_order_auto(order_id)','pass'),('reward','db.reward_referrer_if_first_purchase(order["user_id"], order["final_price"] or product["price"])','pass'),('reward_base','order["final_price"] or product["price"]','invoice["amount_toman"]'),('recipient','"chat_id": order["user_id"]','"chat_id": invoice["user_id"]'),('delivery_owner','order["user_id"], product["name"], [r["subscription_url"]','invoice["user_id"], product["name"], [r["subscription_url"]'),('delivery_price','final_price=order["final_price"]','final_price=invoice["amount_toman"]'),('release','db.release_order_claim(order_id)','pass'),('admins','admin_ids = db.list_admins()','admin_ids = []'),('typed','except (ProvisionError, DirectProvisionError) as e:','except ValueError as e:')]:
  yield name,change(ref,entry,lambda s:block(s,lambda t:once(t,b,a))),direct
 for name,b,a in [('inactive','if not server or not server["is_active"]:','if not server:'),('volume','volume_gb = product["auto_provision_volume_gb"]','volume_gb = 1'),('duration','product["duration_days"] if product["duration_days"] is not None else 30','product["duration_days"] or 30'),('names','planned_usernames(order["config_name"], quantity)','planned_usernames("wrong", quantity)'),('rollback','await provider.delete_user(item["username"])','pass'),('persist','db.add_custom_config(','(lambda *a, **kw: None)('),('owner','user_id, server["id"], item["username"]','9999, server["id"], item["username"]'),('linkage','order_id=order_id, source="direct_product"','order_id=None, source="direct_product"'),('swallow','except Exception:\n                # مسیر','except ValueError:\n                # مسیر')]:
  yield name,ref,once(direct,b,a)
