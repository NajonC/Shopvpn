"""B05 P10 C17/C18: actual signed customer GET routing and real synthetic reads."""
import pytest
import sqlite3
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini,_call,_reseller,MAIN_TOKEN,TENANT_TOKEN
from tests.integration.test_composite_ai_catalog_legacy import dump
import database

USER=5001

@pytest.fixture
def gets(mini,monkeypatch):
 c=mini;c.db=c.main;c.trace=[];c.auth=[]
 db=c.main;db.set_setting('auto_provision_max_qty','17');db.add_or_update_user(USER,'u5001','U')
 c.cat=db.add_category('Active category');c.p=db.add_product(c.cat,'Selected',12000,description='Selected description',is_auto_provision=True)
 c.sibling=db.add_product(c.cat,'Legacy sibling',7000,description='Sibling description')
 other=db.add_category('Inactive category');c.decoy=db.add_product(other,'Outside selected inventory',9000,is_auto_provision=True)
 with db._get_conn() as conn:conn.execute('UPDATE categories SET is_active=0 WHERE id=?',(other,))
 db.add_configs(c.p,['vless://synthetic@a.invalid','vless://synthetic@b.invalid','vless://synthetic@c.invalid']);db.add_configs(c.sibling,['vless://synthetic@d.invalid','vless://synthetic@e.invalid'])
 db.update_reseller_tier('silver',is_enabled=1,permanent_discount_percent=5)
 with db._get_conn() as conn:
  conn.execute('UPDATE users SET reseller_tier=?,reseller_discount_percent=? WHERE telegram_id=?',('silver',3,USER))
  conn.execute('INSERT OR REPLACE INTO reseller_tier_qty_discounts(tier_code,min_qty,discount_percent) VALUES (?,?,?)',('silver',2,15))
 c.tier=dict(db.get_reseller_tier('silver'))
 for name in ['count_available_configs','get_tier_price_info']:
  real=getattr(db,name)
  def observe(*a,_name=name,_real=real,**kw):c.trace.append((_name,a,kw));return _real(*a,**kw)
  monkeypatch.setattr(db,name,observe)
 # Observe actual successful authentication's own existing user upsert separately.
 # Record real auth separately; composite refusals use pre-request SQL snapshots.
 real=database.Database.add_or_update_user
 def authenticate(db,*a,**kw):
  result=real(db,*a,**kw);c.auth.append((a,kw,db.db_path,dump(db),dump(c.main)));return result
 monkeypatch.setattr(database.Database,'add_or_update_user',authenticate)
 return c

def project(c,monkeypatch,marker):
 c.native_representation_errors=[]
 real=c.main.get_product;products=c.main.get_products;inventory=c.main.get_reseller_product_inventory
 def convert(row):
  if row is None:return None
  if marker == 'native':
   if not isinstance(row, sqlite3.Row):c.native_representation_errors.append('product')
   assert 'service_kind' not in row.keys(), 'native customer product unmarked'
   return row
  v=dict(row);v.pop('service_kind',None)
  if v['id']==c.p and marker in ('legacy','composite'):v['service_kind']=marker
  if v['id']==c.decoy and marker=='unrelated':v['service_kind']='composite'
  return v
 monkeypatch.setattr(c.main,'get_product',lambda pid:convert(real(pid)))
 monkeypatch.setattr(c.main,'get_products',lambda *a,**kw:[convert(p) for p in products(*a,**kw)])
 class Inventory(dict):
  def __getitem__(self,key):
   if key=='name':c.trace.append(('inventory_export',dict(self)))
   return super().__getitem__(key)
 def selected(uid):
  rows=[]
  for r in inventory(uid):
   v=dict(r);p=convert(real(v['product_id']))
   if 'service_kind' in p.keys():v['service_kind']=p['service_kind']
   rows.append(Inventory(v))
  return rows
 monkeypatch.setattr(c.main,'get_reseller_product_inventory',selected)

@pytest.mark.parametrize('entry',['catalog','quote','overview'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_customer_get(gets,monkeypatch,entry,marker):
 c=gets;db=c.main;tenant=None
 if entry=='overview':
  tenant=_reseller(db,c.rd);db.set_reseller_miniapp_enabled(1,True)
  db.set_reseller_status(USER,True);db.set_reseller_supply_model(USER,'fixed_product',c.p)
  db.set_reseller_product_credit(USER,c.p,7);db.set_reseller_product_credit(USER,c.sibling,0)
  db.add_or_update_user(5002,'u5002','Other');db.set_reseller_product_credit(5002,c.decoy,11)
 project(c,monkeypatch,marker);c.trace.clear();c.auth.clear()
 before=dump(db);local_before=dump(tenant) if tenant else None
 path={'catalog':'/api/catalog','quote':f'/api/tier-quote?product_id={c.p}&quantity=2','overview':'/api/reseller/overview?b=1'}[entry]
 try:
  code,result=_call(c.server,'GET',path,token=TENANT_TOKEN if tenant else MAIN_TOKEN,tg_id=USER)
  assert not c.native_representation_errors, 'native customer product representation at reference boundary'
  assert code!=500, 'unexpected HTTP500'
  if marker=='composite':
   assert c.auth==[], 'composite customer GET authenticated before refusal'
   assert dump(db)==before and (not tenant or dump(tenant)==local_before), 'composite customer GET pre-request SQL including sqlite_sequence unchanged'
   assert c.trace==[], 'composite customer GET reached own stock/pricing/inventory export'
   assert code==403 and result=={'detail':'composite_unsupported'}, 'explicit customer GET composite refusal'
   return
  assert len(c.auth)==1 and c.auth[0][0]==(USER,'u5001','U') and c.auth[0][1]=={}, 'actual authenticated owner customer identity'
  assert c.auth[0][2]==(tenant.db_path if tenant else db.db_path), 'exact authentication database'
  assert dump(db)==c.auth[0][4], 'customer GET changed SQL after actual authentication'
  if tenant:assert dump(tenant)==c.auth[0][3], 'overview changed tenant SQL after authentication'
  else:assert c.auth[0][3]==c.auth[0][4]
  assert code==200, 'permitted customer GET must succeed'
  if entry=='catalog':
   assert c.trace==[('count_available_configs',(c.p,),{}),('count_available_configs',(c.sibling,),{})], 'exact catalog selected stock reads'
   assert result==[{'id':c.cat,'name':'Active category','products':[{'id':c.p,'name':'Selected','price':12000,'description':'Selected description','stock':17,'is_auto_provision':True},{'id':c.sibling,'name':'Legacy sibling','price':7000,'description':'Sibling description','stock':2,'is_auto_provision':False}]}], 'exact legacy catalog payload'
  elif entry=='quote':
   assert c.trace==[('get_tier_price_info',(USER,12000,2),{})], 'exact quote actor unit price quantity2'
   assert result=={'percent':15,'amount':3600,'total':24000,'total_after':20400,'title':c.tier['title'],'icon':c.tier['icon']}, 'exact quantity2 discount quote'
  else:
   assert len(c.trace)==1 and c.trace[0][0]=='inventory_export' and c.trace[0][1]['product_id']==c.p, 'exact owned inventory export only'
   assert result['inventory']==[{'product_id':c.p,'qty':7,'name':'Selected'}], 'exact owned inventory id name quantity'
   tier=dict(db.get_reseller_tier('gold'))
   assert result['tier']=={'code':'gold','title':tier['title'],'icon':tier['icon'],'model':'fixed_product'}
   assert result['supply']=={'model':'fixed_product','credit_gb':0,'fixed_product_id':c.p}
   assert result['sales']=={'revenue_toman':0,'paid_orders':0,'configs_created':0,'volume_sold_gb':0}
   assert result['credit_log']==[dict(r) for r in db.get_reseller_credit_log(USER,8)], 'generic account credit log retained'
 finally:
  if tenant:tenant.close()


def test_nonfixed_overview(gets,monkeypatch):
 c=gets;db=c.main;tenant=_reseller(db,c.rd);db.set_reseller_miniapp_enabled(1,True)
 db.set_reseller_status(USER,True);db.set_reseller_supply_model(USER,'volume_credit',None);db.adjust_reseller_credit(USER,12)
 project(c,monkeypatch,'unrelated');c.auth.clear();c.trace.clear()
 try:
  code,result=_call(c.server,'GET','/api/reseller/overview?b=1',token=TENANT_TOKEN,tg_id=USER)
  assert not c.native_representation_errors, 'native customer product representation at reference boundary'
  assert code!=500, 'unexpected HTTP500'
  assert code==200 and result['inventory']==[] and result['supply']=={'model':'volume_credit','credit_gb':12,'fixed_product_id':None}, 'nonfixed dashboard retained'
  assert len(c.auth)==1 and c.auth[0][:3]==((USER,'u5001','U'),{},tenant.db_path), 'exact single nonfixed authentication arguments database'
  assert result['sales']=={'revenue_toman':0,'paid_orders':0,'configs_created':0,'volume_sold_gb':0} and c.trace==[]
  assert dump(db)==c.auth[0][4] and dump(tenant)==c.auth[0][3]
 finally:tenant.close()


@pytest.mark.parametrize('entry', ['catalog', 'quote', 'overview'])
def test_native_customer_get(gets, monkeypatch, entry):
 test_customer_get(gets, monkeypatch, entry, 'native')


def assert_signed_admission(c,db,tenant,before,local_before,code,result,blocked):
 assert code!=500, 'unexpected HTTP500'
 if blocked:
  assert c.auth==[], 'composite signed admission authenticated before refusal'
  assert dump(db)==before and (tenant is None or dump(tenant)==local_before), 'composite signed admission pre-request SQL including sqlite_sequence unchanged'
  assert c.trace==[], 'composite signed admission reached business effect'
  assert code==403 and result=={'detail':'composite_unsupported'}, 'explicit signed admission composite refusal'
 else:
  assert code==200, 'permitted signed admission must succeed'
  assert len(c.auth)==1 and c.auth[0][:3]==((USER,'u5001','U'),{},tenant.db_path if tenant else db.db_path), 'exact single signed authentication arguments database'
  assert dump(db)==c.auth[0][4] and (tenant is None or dump(tenant)==c.auth[0][3]), 'permitted reads after exact real authentication'


@pytest.mark.parametrize('composite',[False,True])
def test_catalog_entire_active_selection(gets,monkeypatch,composite):
 c=gets;db=c.main
 later_cat=db.add_category('Second active category');later=db.add_product(later_cat,'Later selected',8000,description='Later description')
 db.add_configs(later,['vless://synthetic@later.invalid'])
 project(c,monkeypatch,'unrelated')  # inactive composite decoy remains permitted
 actual=db.get_products
 def selected(cat,*a,**kw):
  rows=actual(cat,*a,**kw)
  return [{**dict(r),'service_kind':'composite'} if composite and r['id']==later else r for r in rows]
 monkeypatch.setattr(db,'get_products',selected)
 c.trace.clear();c.auth.clear();before=dump(db)
 code,result=_call(c.server,'GET','/api/catalog',token=MAIN_TOKEN,tg_id=USER)
 assert_signed_admission(c,db,None,before,None,code,result,composite)
 if not composite:
  assert c.trace==[('count_available_configs',(c.p,),{}),('count_available_configs',(c.sibling,),{}),('count_available_configs',(later,),{})], 'entire catalog stock counted once per selected product in displayed order'
  assert result==[{'id':c.cat,'name':'Active category','products':[{'id':c.p,'name':'Selected','price':12000,'description':'Selected description','stock':17,'is_auto_provision':True},{'id':c.sibling,'name':'Legacy sibling','price':7000,'description':'Sibling description','stock':2,'is_auto_provision':False}]},{'id':later_cat,'name':'Second active category','products':[{'id':later,'name':'Later selected','price':8000,'description':'Later description','stock':1,'is_auto_provision':False}]}], 'entire catalog exact ordered payload'


@pytest.mark.parametrize('marker',['ordinary','composite','foreign_composite'])
def test_overview_configured_zero_balance(gets,monkeypatch,marker):
 c=gets;db=c.main;tenant=_reseller(db,c.rd);db.set_reseller_miniapp_enabled(1,True)
 try:
  db.set_reseller_status(USER,True);db.set_reseller_supply_model(USER,'fixed_product',c.p)
  db.set_reseller_product_credit(USER,c.p,0);db.set_reseller_product_credit(USER,c.sibling,4)
  db.add_or_update_user(5002,'u5002','Other');db.set_reseller_status(5002,True)
  db.register_reseller_bot('synthetic-other-tenant-token','otherbot',5002,'Other',str(c.rd/'other.db'))
  db.set_reseller_supply_model(5002,'fixed_product',c.decoy);db.set_reseller_product_credit(5002,c.decoy,11)
  project(c,monkeypatch,'composite' if marker=='composite' else 'unrelated' if marker=='foreign_composite' else None)
  c.trace.clear();c.auth.clear();before=dump(db);local_before=dump(tenant)
  code,result=_call(c.server,'GET','/api/reseller/overview?b=1',token=TENANT_TOKEN,tg_id=USER)
  assert_signed_admission(c,db,tenant,before,local_before,code,result,marker=='composite')
  if marker!='composite':
   assert len(c.trace)==1 and c.trace[0][0]=='inventory_export' and c.trace[0][1]['product_id']==c.sibling, 'zero configured supply exports only different owned positive inventory'
   assert result['inventory']==[{'product_id':c.sibling,'name':'Legacy sibling','qty':4}], 'exact different owned inventory item id name quantity'
   assert result['supply']=={'model':'fixed_product','credit_gb':0,'fixed_product_id':c.p}, 'zero balance configured product id retained'
   assert result['credit_log']==[dict(x) for x in db.get_reseller_credit_log(USER,8)], 'zero supply generic credit log retained'
 finally:tenant.close()


@pytest.mark.parametrize('entry',['catalog','quote','overview'])
def test_invalid_signature_no_composite_disclosure(gets,monkeypatch,entry):
 c=gets;db=c.main;tenant=_reseller(db,c.rd) if entry=='overview' else None
 try:
  if tenant:
   db.set_reseller_miniapp_enabled(1,True);db.set_reseller_supply_model(USER,'fixed_product',c.p)
  project(c,monkeypatch,'composite');c.trace.clear();c.auth.clear();before=dump(db);local_before=dump(tenant) if tenant else None
  path={'catalog':'/api/catalog','quote':f'/api/tier-quote?product_id={c.p}&quantity=2','overview':'/api/reseller/overview?b=1'}[entry]
  code,result=_call(c.server,'GET',path,init_data='synthetic-invalid-signature')
  assert code==401 and result=={'detail':'initData نامعتبر است.'}, 'invalid signature cannot disclose composite status'
  assert c.auth==[] and c.trace==[] and dump(db)==before and (tenant is None or dump(tenant)==local_before), 'invalid signature leaves both databases and business untouched'
 finally:
  if tenant:tenant.close()


def test_foreign_overview_no_composite_disclosure(gets,monkeypatch):
 c=gets;db=c.main;tenant=_reseller(db,c.rd);db.set_reseller_miniapp_enabled(1,True)
 try:
  db.add_or_update_user(5002,'u5002','Other');db.set_reseller_supply_model(USER,'fixed_product',c.p)
  project(c,monkeypatch,'composite');c.trace.clear();c.auth.clear()
  code,result=_call(c.server,'GET','/api/reseller/overview?b=1',token=TENANT_TOKEN,tg_id=5002)
  assert code==403 and result=={'detail':'این داشبورد فقط برای مالک نمایندگی است.'}, 'foreign selector cannot disclose configured composite status'
  assert c.trace==[], 'foreign selector cannot export inventory'
 finally:tenant.close()
