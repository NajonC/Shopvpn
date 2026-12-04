"""R62: configured gateway and typed invoice admission at each callback path.

Real tenant routing, HMAC, parser, SQL, amount rendering and custom wrapper;
only HTTP transport and downstream fulfillment are synthetic.
"""
import asyncio, hashlib, hmac, json
import httpx, pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini, _reseller
from tests.integration.test_composite_selected_signed_webhooks import typed_seed, USER, NEGATIVES, CONTROLS
from tests.integration.test_composite_ai_catalog_legacy import dump
import database

PATHS=('txn','gateway_ref','query_txn','verify','no_verify')
CASES=[(path,mode) for path in PATHS for mode in (*NEGATIVES,*CONTROLS)]

@pytest.mark.parametrize('path,mode',CASES,ids=[f'{p}-{m}' for p,m in CASES])
def test_selected_custom_callback(mini,monkeypatch,caplog,path,mode):
 db=_reseller(mini.main,mini.rd)
 try:
  c=typed_seed(db,monkeypatch,mode);events=[];secret='synthetic-callback-secret'
  config={'credentials':{'secret':secret},'webhook_auth':{'mode':'hmac_sha256','header_name':'X-Signature','secret_field':'secret'},
   'webhook_mapping':{'txn_id_path':'body.txn','status_path':'body.status','success_values':['paid'],'amount_path':'body.amount'},
   'verify_enabled':path!='no_verify','amount_currency':'rial','amount_multiplier':2,'amount_tolerance_percent':1,
   'verify_request':{'url':'https://synthetic.invalid/{tenant_id}/verify','body':{'amount':'{amount}','toman':'{amount_toman}','ref':'{gateway_ref}','txn':'{order_id}','query':'{query.code}'}},
   'verify_response':{'status_path':'result.state','success_values':['paid'],'amount_path':'result.amount'}}
  other_gid=db.create_custom_gateway('other','Other',config,enabled=True)
  gid=db.create_custom_gateway('synthetic','Selected',config,enabled=True)
  other=db.create_custom_gateway_invoice(other_gid,'synthetic-txn',c.kind,c.ref,USER,17)
  sibling=db.create_custom_gateway_invoice(gid,'sibling-txn',c.kind,999,USER+1,23)
  iid=db.create_custom_gateway_invoice(gid,'synthetic-txn',c.kind,c.ref,USER,900)
  db.set_custom_gateway_invoice_gateway_ref(iid,'synthetic-ref')
  db.set_custom_gateway_invoice_gateway_ref(other,'synthetic-ref')
  main_gid=mini.main.create_custom_gateway('synthetic','Main',config,enabled=True)
  mini.main.create_custom_gateway_invoice(main_gid,'synthetic-txn',c.kind,c.ref,USER,55)
  read=db.get_custom_gateway_invoice;invoice=dict(read(iid));siblings=[dict(read(x)) for x in (other,sibling)]
  before=dump(db);main_before=dump(mini.main)
  for method,label in [('get_custom_gateway_invoice_by_txn','txn'),('get_custom_gateway_invoice_by_gateway_ref','ref'),('update_custom_gateway_invoice_status','status'),('log_webhook_event','log')]:
   real=getattr(database.Database,method)
   def call(self,*a,_real=real,_label=label,**kw):
    if self.db_path==db.db_path:events.append((_label,a,kw,dict(read(iid))))
    return _real(self,*a,**kw)
   monkeypatch.setattr(database.Database,method,call)
  compute=mini.server.custom_gateway_payment.compute_send_amount
  async def amount(d,conf,value):
   events.append(('compute',d.db_path,conf,value,dict(read(iid))))
   return await compute(d,conf,value)
  monkeypatch.setattr(mini.server.custom_gateway_payment,'compute_send_amount',amount)
  async def transport(method,url,headers,body_type,body):
   events.append(('remote',method,url,headers,body_type,body,dict(read(iid))))
   return {'result':{'state':'paid','amount':891}}
  monkeypatch.setattr(mini.server.payment_engine,'_http_request',transport)
  async def complete(d,tenant,row):
   events.append(('complete',d.db_path,tenant.tenant_id,dict(row),dict(read(iid)),[dict(x) for x in d.get_recent_webhook_logs()]))
  monkeypatch.setattr(mini.server,'_complete_generic_gateway_payment',complete)
  webhook=path in ('txn','gateway_ref','query_txn')
  body={'txn':'synthetic-ref' if path=='gateway_ref' else 'unknown' if path=='query_txn' else 'synthetic-txn','status':'paid','amount':891}
  raw=json.dumps(body,separators=(',',':')).encode();signature=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
  async def invoke():
   async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mini.server.app,raise_app_exceptions=False),base_url='http://miniapp.test') as client:
    if webhook:return await client.post('/api/webhooks/custom/synthetic?b=1'+('&txn=synthetic-txn' if path=='query_txn' else ''),content=raw,headers={'X-Signature':signature})
    return await client.get('/api/pay/custom/synthetic/return?b=1&txn=synthetic-txn&code=synthetic-code')
  response=asyncio.run(invoke());assert response.status_code!=500,'selected custom unexpected HTTP500'
  assert dump(mini.main)==main_before,'selected custom exact actual tenant preserved'
  lookups=[('txn',(gid,body['txn']),{},invoice)] if webhook else [('txn',(gid,'synthetic-txn'),{},invoice)]
  if path in ('gateway_ref','query_txn'):lookups.append(('ref',(gid,body['txn']),{},invoice))
  if path=='query_txn':lookups.append(('txn',(gid,'synthetic-txn'),{},invoice))
  assert events[:len(lookups)]==lookups,'selected custom configured gateway exact invoice lookup arguments'
  effects=events[len(lookups):]
  if mode in NEGATIVES:
   assert dump(db)==before and effects==[],'selected custom admission before verification log status result completion'
   assert response.status_code==403 and response.json()=={'detail':'composite_unsupported'},'selected custom explicit refusal'
   assert not any(s in response.text+caplog.text for s in ('SECRET-custom','https://secret',secret,'synthetic-key')),'selected custom secret-free refusal'
   return
  assert response.status_code==200 and (response.json()=={'status':'ok'} if webhook else ('پرداخت شما تایید شد' in response.text)==(path=='verify')),'selected custom exact permitted response HTML'
  after=dict(read(iid));expected={**invoice,'status':'failed' if path=='no_verify' else 'completed','updated_at':after['updated_at']}
  assert after==expected and [dict(read(x)) for x in (other,sibling)]==siblings,'selected custom exact invoice status owner amount siblings'
  assert effects and effects[0][0]==('log' if webhook else 'compute' if path=='verify' else 'status'),'selected custom first effect order'
  if webhook:
   log={'gateway':'custom:synthetic','txn_id':body['txn'],'verified':True,'status':'True','raw_body':json.dumps(body,ensure_ascii=False)}
   assert effects[0]==('log',(),log,invoice),'selected custom exact verified log arguments'
   assert [e[0] for e in effects]==['log','status','complete'],'selected custom webhook log status completion order'
   assert effects[1]==('status',(iid,'completed'),{},invoice),'selected custom exact status arguments'
  elif path=='verify':
   assert [e[0] for e in effects]==['compute','remote','status','complete'],'selected custom return compute remote status completion order'
   assert effects[0]==('compute',db.db_path,config,900,invoice),'selected custom exact compute arguments'
   assert effects[1]==('remote','POST','https://synthetic.invalid/1/verify',{},'json',{'amount':'18000','toman':'900','ref':'synthetic-ref','txn':'synthetic-txn','query':'synthetic-code'},invoice),'selected custom exact verify amount order reference query tenant'
   assert effects[2]==('status',(iid,'completed'),{},invoice),'selected custom exact status arguments'
  else:assert effects==[('status',(iid,'failed'),{},invoice)],'selected custom disabled verify status result order'
  if path!='no_verify':
   assert effects[-1][1:5]==(db.db_path,'1',invoice,after),'selected custom exact original invoice tenant handoff'
   logs=effects[-1][5]
   assert (len(logs)==1 and all(logs[0][k]==v for k,v in log.items())) if webhook else not logs,'selected custom persisted log before handoff'
  with db._get_conn() as conn:
   conn.execute('UPDATE custom_gateway_invoices SET status=?,updated_at=? WHERE id=?',(invoice['status'],invoice['updated_at'],iid))
   conn.execute('DELETE FROM payment_webhook_logs');conn.execute("DELETE FROM sqlite_sequence WHERE name='payment_webhook_logs'")
  assert dump(db)==before,'selected custom unrelated SQL histories preserved'
 finally:db.close()
