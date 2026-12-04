"""R59/R60: actual signed tenant routes select typed association before first effect."""
import asyncio,hashlib,hmac,json
from types import SimpleNamespace
import httpx,pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.characterization.test_unsupported_surfaces import mini,_reseller
from tests.integration.test_composite_ai_catalog_legacy import dump
USER=5101
NEGATIVES=('custom_purchase','custom_target','custom_product','pool_target','pool_product','request_target','request_product')
CONTROLS=('custom_purchase_legacy','custom_legacy','pool_legacy','fixed_legacy','custom_collision','pool_collision','wallet_collision','request_collision','nonfixed','custom_null')
CASES=[(e,m) for e in ('ipn','noapay') for m in (*NEGATIVES,*CONTROLS)]

def typed_seed(db,mp,mode):
 db.add_or_update_user(USER,'buyer','Buyer');db.add_or_update_user(USER+1,'other','Other')
 sid=db.add_panel_server('Synthetic','marzban','https://panel.example.invalid','synthetic','synthetic')
 cat=db.add_category('Ordinary');stock=db.add_product(cat,'Stock',900);supply=db.add_product(cat,'Supply',900)
 db.add_configs(stock,['https://secret.example.invalid/pool'])
 cp=db.create_custom_config_product('SECRET-custom',sid,flat_price_per_gb=1000)
 cc=db.add_custom_config(USER,sid,'selected',10,30,'https://secret.example.invalid/custom',product_id=None if mode=='custom_null' else cp)
 with db._get_conn() as conn:
  pool=conn.execute('SELECT id FROM configs').fetchone()[0];conn.execute('UPDATE configs SET is_used=1,assigned_user_id=? WHERE id=?',(USER,pool))
 db.create_order(USER,supply,900)
 purchase=mode.startswith('custom_purchase');custom=mode.startswith('custom') and not purchase;pool_branch=mode.startswith('pool')
 oid=db.create_custom_config_order(USER,10,'selected',sid,900,wallet_used=0,custom_product_id=cp,custom_duration_days=30) if purchase else db.create_renewal_order(USER,'custom' if custom else 'config',cc if custom else pool,'full',20,30,900) if custom or pool_branch else db.create_order(USER,stock,900)
 db.create_reseller_request(USER,10,'Freeform');rid=db.create_reseller_request(USER,0,'Selected fixed',supply_model='fixed_product',supply_product_id=supply,supply_qty=3,bot_choice='none');assert oid==rid
 db.create_topup(USER,321);topup=db.create_topup(USER,321);assert topup==oid
 if mode=='nonfixed':
  with db._get_conn() as conn:conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(rid,))
 for name in ('get_order','get_product','get_custom_config_product','get_custom_config_owned','get_config_by_id','get_reseller_request'):
  real=getattr(database.Database,name)
  def project(self,*a,_name=name,_real=real,**kw):
   row=_real(self,*a,**kw)
   if self.db_path!=db.db_path or row is None:return row
   v=dict(row);v.pop('service_kind',None);i=a[0]
   marked=(_name=='get_order' and i==oid and mode in ('wallet_collision','request_collision')) or (_name=='get_product' and i==stock and mode=='custom_collision') or (_name=='get_custom_config_owned' and i==cc and mode=='custom_target') or (_name=='get_custom_config_product' and i==cp and mode in ('custom_product','custom_purchase','pool_collision')) or (_name=='get_config_by_id' and i==pool and mode=='pool_target') or (_name=='get_product' and i==stock and mode=='pool_product') or (_name=='get_reseller_request' and i==rid and mode=='request_target') or (_name=='get_product' and i==supply and mode in ('request_product','nonfixed'))
   if marked:v['service_kind']='composite'
   return v
  mp.setattr(database.Database,name,project)
 kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request' if mode in ('request_target','request_product','fixed_legacy','request_collision','nonfixed') else 'order'
 return SimpleNamespace(oid=oid,rid=rid,cp=cp,cc=cc,pool=pool,stock=stock,supply=supply,kind=kind,ref=topup if kind=='wallet_topup' else rid if kind=='reseller_request' else oid)

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_signed_webhook(mini,monkeypatch,caplog,entry,mode):
 db=_reseller(mini.main,mini.rd)
 try:
  c=typed_seed(db,monkeypatch,mode);events=[];secret='synthetic-webhook-secret';token='synthetic-selected'
  db.set_setting('nowpayments_ipn_secret',secret);db.set_setting('noapay_webhook_secret',secret);db.set_setting('noapay_api_key','synthetic-key')
  if entry=='ipn':
   def create(d,number,ref,user=USER):return d.create_extra_invoice('nowpayments',c.kind,ref,user,900,remote_id='remote-'+number,order_number=number,meta={'payment_id':'old-payment','payment_status':'waiting','keep':'preserved','price_usd':2})
   other=create(db,'other',999);third=create(db,'third',999,USER+1);iid=create(db,token,c.ref);main_iid=create(mini.main,token,c.ref)
   read=db.get_extra_invoice;method='merge_extra_invoice_meta'
   body={'order_id':token,'payment_id':7351,'payment_status':'confirmed'};canonical=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode();signature=hmac.new(secret.encode(),canonical,hashlib.sha512).hexdigest();headers={'x-nowpayments-sig':signature};url='/api/webhooks/nowpayments?b=1'
  else:
   create=db.create_noapay_invoice;other=create('synthetic-other',c.kind,999,USER,700,7);third=create('synthetic-third',c.kind,999,USER+1,700,7);iid=create(token,c.kind,c.ref,USER,900,9);mini.main.create_noapay_invoice(token,c.kind,c.ref,USER,900,9)
   read=db.get_noapay_invoice;method='update_noapay_invoice_status'
   body={'invoice_token':token,'status':'completed','user_id':99999,'amount':999999};raw=json.dumps(body,separators=(',',':')).encode();headers={'X-Starbot-Signature':hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()};url='/api/webhooks/noapay?b=1'
   real_lookup=database.Database.get_noapay_invoice_by_token
   def lookup(self,*a,**kw):
    row=real_lookup(self,*a,**kw)
    if self.db_path==db.db_path:events.append(('lookup',a,dict(row) if row else None))
    return row
   monkeypatch.setattr(database.Database,'get_noapay_invoice_by_token',lookup)
   async def remote(key,external):events.append(('remote',key,external,dict(read(iid))));return {'status':'completed'}
   monkeypatch.setattr(mini.server.noapay_payment.noapay_client,'get_invoice',remote)
   actual=mini.server.noapay_payment.try_verify_and_finalize
   async def verify(d,row):events.append(('verify',d.db_path,dict(row)));return await actual(d,row)
   monkeypatch.setattr(mini.server.noapay_payment,'try_verify_and_finalize',verify)
   async def complete(d,tenant,row):events.append(('complete',d.db_path,tenant.tenant_id,dict(row),[dict(x) for x in d.get_recent_webhook_logs()]))
   monkeypatch.setattr(mini.server,'_complete_generic_gateway_payment',complete)
  assert iid!=c.ref
  invoice=dict(read(iid));siblings=[dict(read(x)) for x in (other,third)];before=dump(db);main_before=dump(mini.main)
  actual_write=getattr(database.Database,method)
  def write(self,*a,**kw):events.append(('write',self.db_path,a,kw,dict(read(iid))));return actual_write(self,*a,**kw)
  monkeypatch.setattr(database.Database,method,write)
  actual_log=database.Database.log_webhook_event
  def log(self,*a,**kw):events.append(('log',self.db_path,a,kw,dict(read(iid))));return actual_log(self,*a,**kw)
  monkeypatch.setattr(database.Database,'log_webhook_event',log)
  async def invoke():
   async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mini.server.app,raise_app_exceptions=False),base_url='http://miniapp.test') as client:
    return await client.post(url,headers=headers,**({'json':body} if entry=='ipn' else {'content':raw}))
  response=asyncio.run(invoke());assert response.status_code!=500,'unexpected selected webhook HTTP500'
  assert dump(mini.main)==main_before,'selected webhook exact tenant preserved'
  if mode in NEGATIVES:
   assert dump(db)==before and [e[0] for e in events]==([] if entry=='ipn' else ['lookup']),'selected signed webhook admission before metadata verify status log handoff'
   assert response.status_code==403 and response.json()=={'detail':'composite_unsupported'},'explicit selected signed webhook refusal'
   assert not any(x in response.text+caplog.text for x in ('SECRET-custom','https://secret','synthetic-key',secret,token)),'selected signed webhook secret-free refusal'
   return
  assert response.status_code==200 and response.json()==({'ok':True} if entry=='ipn' else {'status':'ok'}),'selected signed webhook exact allowed response'
  after=dict(read(iid));expected={**invoice,'updated_at':after['updated_at']}
  if entry=='ipn':expected['meta']=json.dumps({'payment_id':'7351','payment_status':'confirmed','keep':'preserved','price_usd':2},ensure_ascii=False)
  else:expected['status']='completed'
  assert after==expected and [dict(read(x)) for x in (other,third)]==siblings,'selected signed webhook exact invoice metadata status amount owner siblings'
  if entry=='ipn':
   assert events==[('write',db.db_path,(iid,{'payment_id':'7351','payment_status':'confirmed'}),{},invoice)],'selected IPN exact merge arguments tenant ordering'
  else:
   assert [e[0] for e in events]==['lookup','verify','remote','write','log','lookup','complete'],'selected Noapay verify status log refetch handoff order'
   assert events[0][1:]==((token,),invoice) and events[1][1:]==(db.db_path,invoice),'selected Noapay exact token verifier input'
   assert events[2][1:]==('synthetic-key',token,invoice) and events[3][1:]==(db.db_path,(token,'completed'),{},invoice),'selected Noapay exact remote status arguments'
   expected_log={'gateway':'noapay','txn_id':token,'verified':True,'status':'verified_now','raw_body':raw.decode()}
   assert events[4][1:]==(db.db_path,(),expected_log,after),'selected Noapay exact verified log after completion'
   assert events[5][1:]==((token,),after),'selected Noapay re-fetch selected completed invoice'
   assert events[6][1:4]==(db.db_path,'1',after),'selected Noapay exact tenant invoice recipient handoff'
   logs=events[6][4];assert len(logs)==1 and all(logs[0][k]==v for k,v in expected_log.items()),'selected Noapay persisted log before handoff'
  # Only the specified selected write/log may differ; all SQL/history/sequence siblings remain.
  with db._get_conn() as conn:
   table='extra_gateway_invoices' if entry=='ipn' else 'noapay_invoices'
   if entry=='ipn':conn.execute(f'UPDATE {table} SET meta=?,updated_at=? WHERE id=?',(invoice['meta'],invoice['updated_at'],iid))
   else:
    conn.execute(f'UPDATE {table} SET status=?,updated_at=? WHERE id=?',(invoice['status'],invoice['updated_at'],iid));conn.execute('DELETE FROM payment_webhook_logs');conn.execute("DELETE FROM sqlite_sequence WHERE name='payment_webhook_logs'")
  assert dump(db)==before,'selected signed webhook unrelated SQL histories preserved'
 finally:db.close()
