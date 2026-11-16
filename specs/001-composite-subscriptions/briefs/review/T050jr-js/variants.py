"""Independent caller guards and critical cancellation/quota effects, scratch only."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jj-jk/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
def segment(s,name):
 if '    async def '+name+'(' in s:return mod.segment(s,name)
 a=s.index('    def '+name+'(');b=s.find('\n    def ',a+1)
 if b<0:b=len(s)
 return a,b,s[a:b]
SOURCES=['handlers_user.py','database.py']
def replace(s,fn,old,new):
 a,b,body=segment(s,fn);assert body.count(old)==1,(fn,old,body.count(old));return s[:a]+body.replace(old,new)+s[b:]
def handler_variants(source):
 ref=source;guards={}
 for fn in ['cb_cancel_flow','cancel_customgw_phone_order','cancel_customgw_phone_renewal']:
  guard="                selected = await asyncio.to_thread(db.get_product, order['product_id'])\n                if ('service_kind' in order.keys() and order['service_kind'] == 'composite') or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite'):\n                    raise ValueError('composite_unsupported')\n"
  anchor='                (await asyncio.to_thread(db.reject_order, order_id))';ref=replace(ref,fn,anchor,guard+anchor);guards[fn]=guard
 for fn,anchor,var,indent in [('_deliver_test_plan','        # رفع باگ','plan',8),('cb_user_test_plan_pick','        await call.message.delete()','plan',8),('get_test_config','        if plans:','p',8)]:
  condition="'service_kind' in plan.keys() and plan['service_kind'] == 'composite'" if var=='plan' else "any('service_kind' in p.keys() and p['service_kind'] == 'composite' for p in plans)"
  guard=' '*indent+'if '+condition+":\n"+' '*(indent+4)+"raise ValueError('composite_unsupported')\n"
  if fn=='get_test_config':guard="        if plans and all('service_kind' in p.keys() and p['service_kind'] == 'composite' for p in plans):\n            raise ValueError('composite_unsupported')\n        if len(plans) > 1 and any('service_kind' in p.keys() and p['service_kind'] == 'composite' for p in plans):\n            await message.answer('composite_unsupported', reply_markup=kb.test_plan_pick_kb([p for p in plans if not ('service_kind' in p.keys() and p['service_kind'] == 'composite')]))\n            return\n"
  if fn=='_deliver_test_plan':
   # insert before the reservation comment without matching its later text
   a,b,body=segment(ref,fn);pos=body.index(anchor);ref=ref[:a]+body[:pos]+guard+body[pos:]+ref[b:]
  else:ref=replace(ref,fn,anchor,guard+anchor)
  guards[fn]=guard
 yield 'reference',ref
 for fn,guard in guards.items():
  yield 'missing_'+fn,replace(ref,fn,guard,'')
  yield 'overstrict_'+fn,replace(ref,fn,guard,guard.replace("== 'composite'","!= 'composite'"))
  if fn.startswith('cancel') or fn=='cb_cancel_flow':
   yield 'order_only_'+fn,replace(ref,fn," or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite')",'')
   yield 'product_only_'+fn,replace(ref,fn,"('service_kind' in order.keys() and order['service_kind'] == 'composite') or ",'')
   yield 'late_'+fn,replace(replace(ref,fn,guard,''),fn,'                (await asyncio.to_thread(db.reject_order, order_id))','                (await asyncio.to_thread(db.reject_order, order_id))\n'+guard)
   yield 'skip_refund_'+fn,replace(ref,fn,'(await asyncio.to_thread(db.reject_order, order_id))','None')
  if fn=='cb_user_test_plan_pick':yield 'late_pick',replace(replace(ref,fn,guard,''),fn,'        await call.message.delete()','        await call.message.delete()\n'+guard)
 guard=guards['_deliver_test_plan']
 yield 'late_reservation',replace(replace(ref,'_deliver_test_plan',guard,''),'_deliver_test_plan','        if not full_access_bot:',guard+'        if not full_access_bot:')
 yield 'skip_reservation',replace(ref,'_deliver_test_plan','if not (await asyncio.to_thread(db.try_reserve_test_slot, message.from_user.id, MAX_TEST_PER_USER)):','if False:')
 yield 'wrong_limited_owner',replace(ref,'_deliver_test_plan','provision_test_config(db, plan, user_id=message.from_user.id)','provision_test_config(db, plan, user_id=1002)')
 yield 'wrong_main_owner',replace(ref,'_deliver_test_plan','provision_test_plan(db, plan, user_id=message.from_user.id)','provision_test_plan(db, plan, user_id=1002)')
 yield 'wrong_delivery',replace(ref,'_deliver_test_plan',"message, result['subscription_url'],","message, 'https://wrong.example.invalid',")

def variants(source,database):
 for name,text in handler_variants(source):yield name,text,database
 ref=next(handler_variants(source))[1]
 for name,old,new in [('no_wallet_refund','self.add_wallet_credit(order["user_id"], order["wallet_used"])','None'),('no_coupon_release','self.decrement_discount_usage(order["discount_code_id"])','None'),('wrong_refund','self.add_wallet_credit(order["user_id"], order["wallet_used"])','self.add_wallet_credit(order["user_id"], order["wallet_used"]+1)')]:
  yield name,ref,replace(database,'reject_order',old,new)
