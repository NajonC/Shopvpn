"""Scratch-only gift dispatch/bookkeeping and independent admin issuer rules."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
replace=mod.replace
SOURCES=['handlers_user.py','handlers_admin.py','database.py']
def variants(user,admin,db):
 gift="            if product is not None and 'service_kind' in product.keys() and product['service_kind'] == 'composite':\n                await bot.send_message(referrer_id, 'composite_unsupported')\n                return\n"
 u=replace(user,'_handle_referral_invite_rewards','            if not product or not product["is_auto_provision"]',gift+'            if not product or not product["is_auto_provision"]')
 bookkeeping="                        if selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite':\n                            result['free_config_product_id'] = int(product_id)\n                            return result\n"
 preselect="        selected_id = self.get_setting('referral_free_config_product_id', '') or ''\n        selected = self.get_product(int(selected_id)) if selected_id else None\n"
 d=replace(db,'apply_referral_invite_rewards','        with self._get_conn() as conn:',preselect+'        with self._get_conn() as conn:')
 d=replace(d,'apply_referral_invite_rewards','                    if invited_count >= threshold:\n','                    if invited_count >= threshold:\n'+bookkeeping)
 selection="        products = [p for p in products if not ('service_kind' in p.keys() and p['service_kind'] == 'composite')]\n"
 a=replace(admin,'cb_admin_random_cfg','        if not products:',selection+'        if not products:')
 pick="        if product is not None and 'service_kind' in product.keys() and product['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
 a=replace(a,'cb_admin_random_cfg_pick','        if product and product["provision_server_id"]:',pick+'        if product and product["provision_server_id"]:')
 yield 'reference',u,a,d
 for name,source,fn,guard in [('gift',u,'_handle_referral_invite_rewards',gift),('bookkeeping',d,'apply_referral_invite_rewards',bookkeeping),('selection',a,'cb_admin_random_cfg',selection),('pick',a,'cb_admin_random_cfg_pick',pick)]:
  for mode in ['missing','overstrict']:
   changed=replace(source,fn,guard,'' if mode=='missing' else guard.replace("== 'composite'","!= 'composite'"))
   if name=='selection' and mode=='overstrict':changed=replace(source,fn,guard,"        products = [p for p in products if 'service_kind' in p.keys() and p['service_kind'] != 'composite']\n")
   yield mode+'_'+name,changed if name=='gift' else u,changed if name in ('selection','pick') else a,changed if name=='bookkeeping' else d
 late=replace(u,'_handle_referral_invite_rewards',gift,'')
 late=replace(late,'_handle_referral_invite_rewards','                prov_results = await provision_direct(db, product, 1, user_id=referrer_id)','                prov_results = await provision_direct(db, product, 1, user_id=referrer_id)\n'+''.join('    '+line+'\n' for line in gift.splitlines()))
 yield 'late_gift_provision',late,a,d
 for name,anchor,indent in [('late_admin_direct','                built = await provision_direct(db, product, quantity=1, user_id=call.from_user.id)',8),('late_admin_stock','        result = (await asyncio.to_thread(db.admin_take_random_config, product_id, call.from_user.id))',0)]:
  late=replace(a,'cb_admin_random_cfg_pick',pick,'');late=replace(late,'cb_admin_random_cfg_pick',anchor,anchor+'\n'+''.join(' '*indent+line+'\n' for line in pick.splitlines()))
  yield name,u,late,d
 for name,old,new in [('gift_owner','user_id=referrer_id','user_id=1001'),('gift_quantity','provision_direct(db, product, 1,','provision_direct(db, product, 2,'),('gift_link',"r['subscription_url']","'https://wrong.example.invalid'")]:
  yield name,replace(u,'_handle_referral_invite_rewards',old,new),a,d
 for name,old,new in [('admin_owner','user_id=call.from_user.id','user_id=1001'),('admin_quantity','quantity=1','quantity=2'),('admin_link',"item['subscription_url']","'https://wrong.example.invalid'")]:
  yield name,u,replace(a,'cb_admin_random_cfg_pick',old,new),d
 yield 'stock_wrong_owner',u,replace(a,'cb_admin_random_cfg_pick','db.admin_take_random_config, product_id, call.from_user.id','db.admin_take_random_config, product_id, 1001'),d
 yield 'stock_not_consumed',u,a,replace(d,'admin_take_random_config','SET is_used=1, assigned_user_id=?','SET is_used=0, assigned_user_id=?')
 yield 'invite_amount',u,a,replace(d,'apply_referral_invite_rewards','(amount, referrer_tg_id),','(amount+1, referrer_tg_id),')
 yield 'invite_blocked',u,a,replace(d,'apply_referral_invite_rewards','if self.get_setting("referral_button_enabled", "1") != "1":','if True:')
 yield 'gift_flag_not_set',u,a,replace(d,'apply_referral_invite_rewards','SET referral_free_config_given=1','SET referral_free_config_given=0')

 late=replace(d,'apply_referral_invite_rewards',bookkeeping,'')
 late=replace(late,'apply_referral_invite_rewards','                        result["free_config_product_id"] = int(product_id)','                        result["free_config_product_id"] = int(product_id)\n'+bookkeeping)
 yield 'late_gift_bookkeeping',u,a,late
 yield 'suppress_invite_notice',replace(u,'_handle_referral_invite_rewards','        if invite_bonus:','        if False:'),a,d
