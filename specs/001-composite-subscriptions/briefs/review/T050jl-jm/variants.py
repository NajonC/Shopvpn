"""Isolation reference and finite money/naming/effect mutations; scratch only."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('catalog_variants',Path(__file__).resolve().parent.parent/'T050jj-jk/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
segment=mod.segment
SOURCES=['handlers_user.py']
def replace(s,fn,old,new):
 a,b,body=segment(s,fn);assert body.count(old)==1,(fn,old,body.count(old));return s[:a]+body.replace(old,new)+s[b:]
def variants(source):
 buy_guard="        if product is not None and 'service_kind' in product.keys() and product['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
 manual_guard="        selected = (await asyncio.to_thread(db.get_product, product_id))\n        if selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
 ref=replace(source,'_buy_start','        stock = ',buy_guard+'        stock = ')
 ref=replace(ref,'buy_receive_config_name','        quantity = ',manual_guard+'        quantity = ')
 yield 'reference',ref
 yield 'missing_buy_guard',replace(ref,'_buy_start',buy_guard,'')
 yield 'missing_manual_guard',replace(ref,'buy_receive_config_name',manual_guard,'')
 yield 'overstrict_buy',replace(ref,'_buy_start',"product['service_kind'] == 'composite'","product['service_kind'] != 'composite'")
 yield 'overstrict_manual',replace(ref,'buy_receive_config_name',"selected['service_kind'] == 'composite'","selected['service_kind'] != 'composite'")
 for name,fn,old,new in [
 ('wrong_debit','_buy_start','-wallet_used','-wallet_used+1'),
 ('skip_coupon','_buy_start','if discount_code_id:','if False:'),
 ('order_quantity','_buy_start','quantity=quantity,','quantity=1,'),
 ('order_base','_buy_start','base_price=total_price,','base_price=total_price+1,'),
 ('order_wallet','_buy_start','wallet_used=wallet_used,','wallet_used=wallet_used+1,'),
 ('order_discount','_buy_start','discount_amount=discount_amount,','discount_amount=discount_amount+1,'),
 ('order_owner','_buy_start','            call.from_user.id,\n            product_id,','            1002,\n            product_id,'),
 ('order_name','_buy_start','config_name=config_name or None,','config_name="wrong",'),
 ('wallet_fraction','_buy_start','min(wallet_credit, price_after_code)','min(wallet_credit, price_after_code)//2'),
 ('pending_state','_buy_start','await state.set_state(BuyFlow.waiting_receipt)','await state.set_state("wrong")'),
 ('skip_clear','_buy_start','if order["final_price"] <= 0:\n                await state.clear()','if order["final_price"] <= 0:\n                pass'),
 ('skip_approval','_buy_start','(await asyncio.to_thread(db.approve_order_auto, order_id))','None'),
 ('wrong_reward_base','_buy_start','call.from_user.id, order["base_price"]','call.from_user.id, order["base_price"]-1'),
 ('wrong_provision_branch','_buy_start','if product["provision_server_id"]:', 'if not product["provision_server_id"]:'),
 ('wrong_buy_quantity','cb_buy_start','int(quantity))','1)'),
 ('wrong_random_name','cb_buy_random_config_name','config_name=""','config_name="wrong"'),
 ('wrong_manual_name','buy_receive_config_name','config_name=base','config_name=suffix'),
 ('wrong_name_state','_buy_start','await state.set_state(BuyFlow.waiting_config_name)','await state.set_state("wrong")'),
 ]:yield name,replace(ref,fn,old,new)
 # Pin financial write ordering without relying on crash timing.
 debit='        if wallet_used > 0:\n            (await asyncio.to_thread(db.add_wallet_credit, call.from_user.id, -wallet_used))\n'
 coupon='        if discount_code_id:\n            (await asyncio.to_thread(db.increment_discount_usage, discount_code_id))\n'
 assert ref.count(debit)==ref.count(coupon)==1
 yield 'coupon_before_debit',ref.replace(debit,'').replace(coupon,coupon+debit)
