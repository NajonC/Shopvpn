"""R53/R54: seven real signed bindings, one assigned typed selection each."""
import re
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import extra_gateway_registry
import extra_gateway_payment
import card_to_card_payment
from tests.characterization.test_unsupported_surfaces import mini, _call, _reseller, MAIN_TOKEN, TENANT_TOKEN
from tests.integration.test_composite_ai_catalog_legacy import dump

USER=5101
BINDINGS={
 'crypto':('new_product','api_order_crypto_invoice'),
 'abangateway':('custom_target','api_order_abangateway_invoice'),
 'blupal':('pool_product','api_order_blupal_invoice'),
 'noapay':('custom_product','api_order_noapay_invoice'),
 'extra':('new_product','api_order_extra_gateway_invoice'),
 'custom':('custom_target','api_order_custom_gateway_invoice'),
 'card_auto':('pool_target','api_order_card_auto_invoice'),
}
CASES=[(k,m) for k in BINDINGS for m in ('protected','legacy','collision','bad_signature','foreign')]+[('crypto','null_product')]

@pytest.mark.parametrize('binding,mode',CASES,ids=[f'{a}-{b}' for a,b in CASES])
def test_selected_signed_invoice(mini,monkeypatch,caplog,binding,mode):
 s=mini.server;main=mini.main;tenant=None;auth=[];events=[]
 if binding!='extra':
  tenant=_reseller(main,mini.rd);main.set_reseller_miniapp_enabled(1,True)
 db=tenant or main;path_db=db.db_path;token=TENANT_TOKEN if tenant else MAIN_TOKEN;tenant_id='1' if tenant else ''
 for uid in (USER,USER+1):db.add_or_update_user(uid,f'u{uid}','U')
 sid=db.add_panel_server('Synthetic','marzban','https://panel.example.invalid','synthetic','synthetic')
 cat=db.add_category('Ordinary');pid=db.add_product(cat,'Ordinary pool',100000);db.add_configs(pid,['https://secret.example.invalid/pool','https://sibling.example.invalid/pool'])
 cp=db.create_custom_config_product('SECRET-selected-custom',sid,flat_price_per_gb=1000)
 cp2=db.create_custom_config_product('Unrelated custom',sid,flat_price_per_gb=1000)
 cc=db.add_custom_config(USER,sid,'renewed',10,30,'https://secret.example.invalid/custom',product_id=cp)
 db.add_custom_config(USER+1,sid,'sibling',10,30,'https://sibling.example.invalid/custom',product_id=cp2)
 with db._get_conn() as conn:
  pool=conn.execute('SELECT id FROM configs ORDER BY id LIMIT 1').fetchone()[0]
  conn.execute('UPDATE configs SET is_used=1,assigned_user_id=? WHERE id=?',(USER,pool))
 selector,handler=BINDINGS[binding]
 oid=db.create_custom_config_order(USER,20,'selected_name',sid,100000,wallet_used=300,custom_product_id=None if mode=='null_product' else cp,custom_duration_days=30) if selector=='new_product' else db.create_renewal_order(USER,'config' if selector.startswith('pool') else 'custom',pool if selector.startswith('pool') else cc,'full',20,30,100000,wallet_used=300)
 sibling=db.create_order(USER+1,pid,100000)
 db.set_setting('force_join_enabled','1');db.set_setting('force_join_channel','@synthetic_channel')
 for key in ('crypto','abangateway','blupal','noapay'):db.set_setting(key+'_payment_enabled','1')
 db.set_setting('card_to_card_auto_enabled','1');db.create_card_to_card_card('0000-0000-0000-0001','Synthetic Holder','Synthetic Bank')
 db.create_custom_gateway('synthetic','Synthetic gateway',{},enabled=True)
 gateway='zarinpal';assert gateway in extra_gateway_registry.GATEWAYS
 monkeypatch.setattr(extra_gateway_payment,'API_BASE_URL','https://mini.example.invalid')
 for field in extra_gateway_registry.GATEWAYS[gateway]['fields']:
  if field['required']:db.set_setting(field['setting'],'1' if field['numeric'] else 'synthetic-key')
 db.set_setting(extra_gateway_registry.enable_setting(gateway),'1')
 # Project only the future discriminator; all identities/associations are real SQL.
 # Tenant authentication resolves a new Database instance, so bind by exact path.
 for name in ('get_custom_config_product','get_custom_config_owned','get_config_by_id','get_product'):
  original=getattr(database.Database,name)
  def project(self,*a,_name=name,_original=original,**kw):
   row=_original(self,*a,**kw)
   if self.db_path!=path_db or row is None:return row
   row=dict(row);row.pop('service_kind',None);ident=a[0]
   negative=mode in ('protected','bad_signature','foreign')
   marked=negative and ((_name=='get_custom_config_product' and ident==cp and selector in ('new_product','custom_product')) or (_name=='get_custom_config_owned' and ident==cc and selector=='custom_target') or (_name=='get_config_by_id' and ident==pool and selector=='pool_target') or (_name=='get_product' and ident==pid and selector=='pool_product'))
   collision=mode=='collision' and ((_name=='get_product' and ident==cp and selector in ('new_product','custom_product')) or (_name=='get_config_by_id' and ident==cc and selector=='custom_target') or (_name=='get_custom_config_owned' and ident==pool and selector=='pool_target') or (_name=='get_custom_config_product' and ident==pid and selector=='pool_product'))
   if marked or collision:row['service_kind']='composite'
   elif mode=='legacy':row['service_kind']='legacy'
   return row
  monkeypatch.setattr(database.Database,name,project)
 real_auth=database.Database.add_or_update_user
 def authenticate(self,*a,**kw):
  result=real_auth(self,*a,**kw);auth.append((self.db_path,a,kw));events.append(('auth',));return result
 monkeypatch.setattr(database.Database,'add_or_update_user',authenticate)
 async def member(tok,channel,uid):
  assert (tok,channel,uid)==(token,'@synthetic_channel',USER+1 if mode=='foreign' else USER),'selected signed membership identity'
  events.append(('member',));return True
 monkeypatch.setattr(s,'_is_channel_member_http',member)
 actual_method=s._require_payment_method_allowed
 def method(database_,amount,key,product_id=None,order=None):
  events.append(('method',database_.db_path,amount,key,product_id,dict(order) if order is not None else None))
  return actual_method(database_,amount,key,product_id,order=order)
 monkeypatch.setattr(s,'_require_payment_method_allowed',method)
 expected_result={'crypto':{'invoice_url':'https://invoice.example.invalid/crypto','txn_id':'txn-crypto'},'abangateway':{'payment_url':'https://invoice.example.invalid/aban','invoice_id':'invoice-aban'},'blupal':{'payment_url':'https://invoice.example.invalid/blupal','invoice_id':'invoice-blupal'},'noapay':{'payment_url':'https://invoice.example.invalid/noapay','invoice_token':'token-noapay'},'custom':{'invoice_url':'https://invoice.example.invalid/custom','txn_id':'txn-custom'},'extra':{'gateway':gateway,'invoice_id':717,'payment_url':'https://invoice.example.invalid/extra','is_stars':False,'payable_amount':99700,'exact_amount_toman':None,'bot_url':None}}
 def dispatch(key):
  async def invoke(*a,**kw):
   events.append(('dispatch',key,a,kw,dump(db),dump(main)));return dict(expected_result[key])
  return invoke
 for key in ('crypto','abangateway','blupal','noapay','custom','extra'):
  name='_create_'+key+'_invoice_for' if key in ('crypto','abangateway','blupal','noapay') else '_create_custom_gateway_invoice_for' if key=='custom' else '_create_extra_gateway_invoice'
  monkeypatch.setattr(s,name,dispatch(key))
 real_card=s._create_card_to_card_invoice_for
 def card(*a,**kw):events.append(('card',a,kw,dump(db),dump(main)));return real_card(*a,**kw)
 monkeypatch.setattr(s,'_create_card_to_card_invoice_for',card);monkeypatch.setattr(card_to_card_payment,'_random_offset',lambda digits:123)
 order=dict(db.get_order(oid));before=dump(db);main_before=dump(main)
 path=f'/api/orders/{oid}/'+(f'extra-invoice/{gateway}' if binding=='extra' else 'custom-invoice/synthetic' if binding=='custom' else 'card-auto-invoice' if binding=='card_auto' else binding+'-invoice')
 if tenant:path+='?b=1'
 route=[r for r in s.app.routes if getattr(r,'endpoint',None) is getattr(s,handler)];assert len(route)==1 and route[0].methods=={'POST'},'actual independent signed registration'
 try:
  code,result=_call(s,'POST',path,token=MAIN_TOKEN if mode=='bad_signature' and tenant else TENANT_TOKEN if mode=='bad_signature' else token,tg_id=USER+1 if mode=='foreign' else USER)
  assert code!=500,'selected signed route must not HTTP500'
  if mode=='protected':
   assert auth==[] and dump(db)==before and dump(main)==main_before,'selected signed pre-request SQL including sqlite_sequence before auth'
   assert events==[],'selected signed before method validation creation reservation publication'
   assert code==403 and result=={'detail':'composite_unsupported'},'explicit selected signed composite refusal'
   assert not any(x in str(result)+caplog.text for x in ('SECRET-selected','https://secret','selected_name')),'selected signed secret-free refusal'
   return
  if mode=='bad_signature':
   assert code==401 and 'composite' not in str(result).lower() and auth==[] and events==[] and dump(db)==before and dump(main)==main_before,'invalid tenant signature does not disclose or write'
   return
  if mode=='foreign':
   assert code==404 and result=={'detail':'سفارش یافت نشد.'} and not any(e[0] in ('dispatch','card','method') for e in events),'foreign order no composite disclosure or dispatch'
   assert auth==[(path_db,(USER+1,f'u{USER+1}','U'),{})],'foreign valid signature exact authentication'
   return
  assert code==200,'permitted selected signed invoice succeeds'
  assert auth==[(path_db,(USER,f'u{USER}','U'),{})],'permitted selected signed authenticates exactly once'
  assert [e[0] for e in events]==['auth','member','method','card' if binding=='card_auto' else 'dispatch'],'selected signed exact auth membership method dispatch order'
  method_event=events[2];key='custom:synthetic' if binding=='custom' else gateway if binding=='extra' else binding
  assert method_event==('method',path_db,99700,key,0,order),'exact selected signed method validation amount product order'
  # Auth upsert is the only SQL effect before native dispatch, even if profile
  # values are identical: AUTOINCREMENT advances exactly once.
  expected=[re.sub(r'(INSERT INTO "sqlite_sequence" VALUES\(\'users\',)([0-9]+)(\);)',lambda m:m[1]+str(int(m[2])+1)+m[3],line) for line in before]
  assert expected!=before
  e=events[-1];assert e[-2]==expected and e[-1]==(expected if not tenant else main_before),'selected signed SQL state at publication'
  if binding=='card_auto':
   assert e[1][0].db_path==path_db and e[1][1:]==('order',oid,USER,99700) and e[2]=={},'exact selected card reservation arguments'
   row=db.get_card_to_card_invoice(result['invoice_id'])
   assert tuple(row[k] for k in ('kind','ref_id','user_id','base_amount_toman','amount_toman','status'))==('order',oid,USER,99700,99823,'pending'),'exact selected card invoice persisted'
   assert result=={'invoice_id':row['id'],'amount_toman':99823,'amount_rial':998230,'base_amount_toman':99700,'card_number':'0000-0000-0000-0001','card_holder':'Synthetic Holder','bank_name':'Synthetic Bank','expires_at':row['expires_at'],'status':'pending'},'native selected card payable response'
  else:
   args=e[2];assert args[0].db_path==path_db and (args[1].tenant_id,args[1].bot_token,args[2])==(tenant_id,token,USER),'exact selected signed tenant actor dispatch'
   label=f'کانفیگ شخصی #{oid} - selected_name' if selector=='new_product' else f'سفارش #{oid} - '
   if binding in ('extra','custom'):
    assert args[3:]==(gateway if binding=='extra' else 'synthetic','order',oid,99700,label) and e[3]=={},'exact selected keyed gateway order amount label'
   else:assert args[3:]==('order',oid,99700) and e[3]=={'order_name':label},'exact selected provider order amount label'
   assert result==expected_result[binding] and dump(db)==expected,'native selected signed invoice fields and SQL'
  assert dict(db.get_order(oid))==order and db.get_order(sibling)['status']=='pending','selected order and sibling terms retained'
  assert mini.alerts==[] and mini.subs==[],'selected invoice no unrelated publication'
 finally:
  if tenant:tenant.close()
