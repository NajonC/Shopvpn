"""Scratch-only AI execution isolation; downstream accepted contracts reused."""
from pathlib import Path
import importlib.util
s=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
replace=m.replace
SOURCES=['handlers_user.py']
HELPER="""    def _b68_row(row):
        return row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite'

    def _b68_item(item):
        return item and any(_b68_row(item.get(k)) for k in ['custom', 'config', 'order'])

"""
def variants(source):
 ref=source.replace('    def _find_my_orders_item(',HELPER+'    def _find_my_orders_item(',1)
 entries=[('ai_chat_receive','                stock = await asyncio.to_thread(db.count_available_configs, product_id)','                ','_b68_row(product)'),('_ai_finalize_wallet_purchase','        stock = None if product["is_auto_provision"]','        ','_b68_row(product)'),('_ai_finalize_wallet_renewal','        if _is_test_item(item):','        ','_b68_item(item)')]
 guards={}
 for fn,anchor,indent,condition in entries:
  g=indent+'if '+condition+":\n"+indent+"    raise ValueError('composite_unsupported')\n";ref=replace(ref,fn,anchor,g+anchor);guards[fn]=g
 g="            if _b68_row(product):\n                raise ValueError('composite_unsupported')\n"
 ref=replace(ref,'_ai_finalize_wallet_renewal','            add_volume = product["auto_provision_volume_gb"] or 0',g+'            add_volume = product["auto_provision_volume_gb"] or 0')
 yield 'reference',ref
 for fn,guard in guards.items():
  yield 'missing_'+fn,replace(ref,fn,guard,'')
  yield 'overstrict_'+fn,replace(ref,fn,guard,guard.replace('_b68_row(product)','product').replace('_b68_item(item)','item'))
  # Action publication after generic reply is still a forbidden continuation effect.
  yield 'late_publication_'+fn,replace(ref,fn,guard,guard[:len(guard)-len(guard.lstrip())]+"await message.answer('late action')\n"+guard)
 yield 'missing_renewal_product',replace(ref,'_ai_finalize_wallet_renewal',g,'')
 for k in ['custom','config','order']:
  yield 'missing_item_'+k,ref.replace("['custom', 'config', 'order']",str([v for v in ['custom','config','order'] if v!=k]))
 for name,old,new in [
 ('purchase_debit','db.add_wallet_credit, user_id, -total_price','db.add_wallet_credit, user_id, -total_price+1'),
 ('purchase_qty','discount_code_id=None, discount_amount=0, quantity=quantity','discount_code_id=None, discount_amount=0, quantity=1'),
 ('purchase_direct_owner','quantity, user_id=user_id, order_id=order_id','quantity, user_id=user_id+1, order_id=order_id'),
 ('purchase_direct_route','await provision_direct(db, product','await provision_auto_config(db, product'),
 ('purchase_no_approve','await asyncio.to_thread(db.approve_order_auto, order_id)','None'),
 ('purchase_no_reward','reward_info = await asyncio.to_thread(db.reward_referrer_if_first_purchase, user_id, order["base_price"])','reward_info = None'),
 ('purchase_wallet_boundary','wallet_credit < total_price','wallet_credit > total_price'),
 ('purchase_wallet_policy','not wallet_allowed or wallet_credit','False or wallet_credit')]:
  if name=='purchase_direct_owner':
   # two independent provisioning branches need independent mutations.
   a,b,body=m.segment(ref,'_ai_finalize_wallet_purchase');assert body.count(old)==2
   for i in [0,1]:
    pos=[j for j in range(len(body)) if body.startswith(old,j)][i];yield name+str(i),ref[:a]+body[:pos]+new+body[pos+len(old):]+ref[b:]
  else:yield name,replace(ref,'_ai_finalize_wallet_purchase',old,new)
 for name,old,new in [('renewal_wallet','wallet_credit < price','wallet_credit > price'),('renewal_target','mode, item["kind"], target_id','mode, item["kind"], target_id+1'),('renewal_volume','add_volume, add_days, price,','add_volume+1, add_days, price,'),('renewal_price','add_volume, add_days, price,','add_volume, add_days, price+1,')]:yield name,replace(ref,'_ai_finalize_wallet_renewal',old,new)
