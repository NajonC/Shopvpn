"""C20/C21 independent registered admin verification and signed tenant IPN effects."""
import asyncio,hashlib,hmac,json,sqlite3
from types import SimpleNamespace
import httpx,pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,TelegramLog,RecordingBot
from tests.characterization.test_unsupported_surfaces import mini,_reseller
from tests.integration.test_composite_ai_catalog_legacy import dump
import handlers_admin,noapay_payment,noapay_client

MARKERS=['order','product','legacy',None,'unrelated','topup_unrelated']
USER=5001


def seed(db,mp,marker):
 db.add_or_update_user(USER,'synthetic','Buyer')
 cat=db.add_category('Invoice');pid=db.add_product(cat,'Selected bank',12000);decoy=db.add_product(cat,'Unrelated',7000)
 db.add_configs(pid,['vless://synthetic@selected.invalid','vless://synthetic@sibling.invalid'])
 oid=db.create_order(USER,pid,12000);other_order=db.create_order(USER,decoy,7000)
 topup=db.create_topup(USER,321)
 originals={n:getattr(db,n) for n in ['get_order','get_product']}
 def convert(row,kind):
  if row is None:return None
  if marker=='native':
   assert isinstance(row,sqlite3.Row), 'native invoice row representation at reference boundary'
   assert 'service_kind' not in row.keys(), 'native invoice row unmarked'
   return row
  r=dict(row);r.pop('service_kind',None)
  if kind:r['service_kind']=kind
  return r
 mp.setattr(db,'get_order',lambda i:convert(originals['get_order'](i),'composite' if marker=='order' and i==oid else 'legacy' if marker=='legacy' else None))
 mp.setattr(db,'get_product',lambda i:convert(originals['get_product'](i),'composite' if (marker=='product' and i==pid) or (marker in ['unrelated','topup_unrelated'] and i==decoy) else 'legacy' if marker=='legacy' else None))
 return SimpleNamespace(pid=pid,decoy=decoy,oid=oid,other_order=other_order,topup=topup,kind='wallet_topup' if marker=='topup_unrelated' else 'order',ref=topup if marker=='topup_unrelated' else oid)

@pytest.mark.parametrize('marker',MARKERS)
def test_admin_noapay_entry(mini,monkeypatch,marker):
 db=mini.main;c=seed(db,monkeypatch,marker);trace=[];log=TelegramLog();bot=RecordingBot(log)
 db.set_setting('noapay_api_key','synthetic-noapay-key');db.set_setting('low_stock_threshold','0')
 other=db.create_noapay_invoice('synthetic-decoy','order',c.other_order,USER,7000,7)
 iid=db.create_noapay_invoice('synthetic-selected',c.kind,c.ref,USER,12000,12)
 invoice=dict(db.get_noapay_invoice(iid));other_before=dict(db.get_noapay_invoice(other));order_before=dict(db.get_order(c.other_order))
 async def remote(key,token):trace.append(('remote',key,token));return {'status':'completed'}
 monkeypatch.setattr(noapay_client,'get_invoice',remote)
 for name in ['try_verify_and_finalize','finalize_paid_order','finalize_paid_topup']:
  real=getattr(noapay_payment,name)
  async def observe(*a,_n=name,_f=real,**kw):
   trace.append((_n,dict(a[1]) if _n=='try_verify_and_finalize' else a[-1],db.get_noapay_invoice(iid)['status']));return await _f(*a,**kw)
  monkeypatch.setattr(noapay_payment,name,observe)
 for name in ['update_noapay_invoice_status','claim_order','take_unused_configs','approve_order','approve_topup']:
  real=getattr(db,name)
  def observe(*a,_n=name,_f=real,**kw):trace.append((_n,a,kw));return _f(*a,**kw)
  monkeypatch.setattr(db,name,observe)
 router=handlers_admin.create_admin_router(db,is_main_bot=True)
 before=dump(db)
 class Message(FakeMessage):
  async def answer(self,text,**kw):
   assert db.get_noapay_invoice(iid)['status']=='completed','Noapay admin result observes completed invoice'
   assert (db.get_topup(c.topup)['status'] if c.kind=='wallet_topup' else db.get_order(c.oid)['status'])=='approved','Noapay admin result must follow actual finalizer SQL'
   return await super().answer(text,**kw)
 async def invoke():
  message=Message(log,9001,from_user=FakeUser(9001));call=FakeCallbackQuery(log,FakeUser(9001),f'check_noapay_invoice:{iid}',message)
  await router.propagate_event('callback_query',call,bot=bot)
 asyncio.run(invoke())
 if marker in ('order','product'):
  assert trace==[], 'composite Noapay entry reached verifier status claim finalizer'
  assert dump(db)==before,'composite Noapay entry changed SQL'
  assert len(log.events)==1 and log.events[0].kind=='callback_answer' and log.events[0].show_alert and log.events[0].text=='composite_unsupported','explicit Noapay entry composite reason'
  return
 assert len(trace)==(5 if c.kind=='wallet_topup' else 7),'permitted Noapay entry must execute all actual helper effects'
 names=[x[0] for x in trace]
 assert trace[0]==('try_verify_and_finalize',invoice,'new'),'exact selected Noapay invoice passed to actual verifier'
 assert trace[1]==('remote','synthetic-noapay-key','synthetic-selected'),'exact selected Noapay remote token'
 assert trace[2]==('update_noapay_invoice_status',('synthetic-selected','completed'),{}),'exact selected invoice completed before finalizer'
 finalizer='finalize_paid_topup' if c.kind=='wallet_topup' else 'finalize_paid_order'
 assert trace[3]==(finalizer,c.ref,'completed'),'exact Noapay finalizer ref and persisted completed status'
 assert db.get_noapay_invoice(iid)['status']=='completed' and dict(db.get_noapay_invoice(other))==other_before,'selected invoice completion sibling retained'
 assert dict(db.get_order(c.other_order))==order_before,'unrelated composite order retained'
 assert log.events[0].kind=='callback_answer' and log.events[0].text=='در حال بررسی...' and not log.events[0].show_alert
 if c.kind=='wallet_topup':
  assert names==['try_verify_and_finalize','remote','update_noapay_invoice_status','finalize_paid_topup','approve_topup'],'actual topup helper sequence'
  assert trace[4]==('approve_topup',(c.topup,),{}) and db.get_wallet_credit(USER)==321 and db.get_topup(c.topup)['status']=='approved','exact selected wallet credit'
  assert db.get_order(c.oid)['status']=='pending'
  assert len(log.events)==2
  expected='✅ پرداخت تایید شد و 321 تومان به کیف پول کاربر اضافه شد.'
 else:
  assert names==['try_verify_and_finalize','remote','update_noapay_invoice_status','finalize_paid_order','claim_order','take_unused_configs','approve_order'],'actual paid order helper sequence'
  assert trace[4]==('claim_order',(c.oid,),{}) and trace[5]==('take_unused_configs',(c.pid,USER,1),{}),'exact selected order claim allocation owner quantity'
  configs=db.get_order_configs(c.oid);assert len(configs)==1 and configs[0]['link']=='vless://synthetic@selected.invalid' and configs[0]['assigned_user_id']==USER,'actual selected bank delivery SQL'
  assert trace[6]==('approve_order',(c.oid,[configs[0]['id']]),{}) and db.get_order(c.oid)['status']=='approved'
  assert db.count_available_configs(c.pid)==1 and db.get_wallet_credit(USER)==0,'stock sibling retained no wallet effect'
  assert [e.kind for e in log.events]==['callback_answer','send_photo','send_message','send_message','message_answer'],'Noapay delivery before exact single final admin message'
  assert any(e.kind=='send_photo' and e.chat_id==USER and f'#{c.oid}' in e.text for e in log.events),'actual delivery photo recipient order'
  assert any(e.kind=='send_message' and e.chat_id==USER and 'vless://synthetic@selected.invalid' in e.text for e in log.events),'actual delivery selected link recipient'
  expected='✅ پرداخت تایید شد و کانفیگ تحویل داده شد.'
 assert log.events[-1].kind=='message_answer' and log.events[-1].chat_id==9001 and log.events[-1].text==expected,'exact admin final result recipient payload'

@pytest.mark.parametrize('marker',MARKERS)
def test_signed_nowpayments_ipn(mini,monkeypatch,marker):
 main=mini.main;db=_reseller(main,mini.rd)
 try:
  c=seed(db,monkeypatch,marker);db.set_setting('nowpayments_ipn_secret','synthetic-ipn-secret')
  other=db.create_extra_invoice('nowpayments','order',c.other_order,USER,7000,remote_id='decoy',order_number='other',meta={'keep':'sibling'})
  iid=db.create_extra_invoice('nowpayments',c.kind,c.ref,USER,12000,remote_id='remote-selected',order_number='selected',meta={'payment_id':'old-payment','payment_status':'waiting','keep':'preserved','price_usd':2})
  before=dump(db);main_before=dump(main);invoice=dict(db.get_extra_invoice(iid));sibling=dict(db.get_extra_invoice(other));trace=[]
  # Real tenant loader opens another instance; class observer delegates real SQL.
  import database
  original=database.Database.merge_extra_invoice_meta
  def observe(self,*a,**kw):
   assert self.db_path==db.db_path,'correct selected tenant merge'
   if marker=='native':
    # Production has no admission lookup; inspect native rows on this actual
    # reopened instance at the real merge boundary as well as reference getters.
    native_order=original_order(self,c.oid)
    native_getters.extend([('get_order',self,native_order),('get_product',self,original_product(self,native_order['product_id']))])
   trace.append((a,kw));return original(self,*a,**kw)
  monkeypatch.setattr(database.Database,'merge_extra_invoice_meta',observe)
  native_getters=[]
  original_order=database.Database.get_order;original_product=database.Database.get_product
  for name in ['get_order','get_product']:
   actual=getattr(db,name)
   def projected(self,i,_name=name,_actual=actual):
    if self.db_path==db.db_path:
     if marker=='native':
      row=(original_order if _name=='get_order' else original_product)(self,i)
      native_getters.append((_name,self,row))
      assert 'service_kind' not in row.keys(), 'native IPN row unmarked'
      return row
     return _actual(i)
    return (original_order if _name=='get_order' else original_product)(self,i)
   monkeypatch.setattr(database.Database,name,projected)
  body={'order_id':'selected','payment_id':7351,'payment_status':'confirmed'}
  canonical=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode();sig=hmac.new(b'synthetic-ipn-secret',canonical,hashlib.sha512).hexdigest()
  async def invoke():
   async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mini.server.app,raise_app_exceptions=False),base_url='http://miniapp.test') as client:
    return await client.post('/api/webhooks/nowpayments?b=1',json=body,headers={'x-nowpayments-sig':sig})
  r=asyncio.run(invoke())
  if marker=='native':
   assert {n for n,instance,row in native_getters}=={'get_order','get_product'}, 'native IPN both actual getter boundaries observed'
   for name,instance,row in native_getters:
    assert instance is not db and instance.db_path==db.db_path, 'native IPN actual reopened tenant instance'
    assert isinstance(row,sqlite3.Row), 'native IPN '+name+' representation at reference boundary'
  assert r.status_code!=500,'unexpected HTTP500'
  assert dump(main)==main_before,'IPN main store unchanged'
  if marker in ('order','product'):
   assert trace==[],'composite IPN reached metadata merge'
   assert dump(db)==before,'composite IPN metadata status SQL unchanged'
   assert r.status_code==403 and r.json()=={'detail':'composite_unsupported'},'explicit IPN composite reason'
   return
  assert r.status_code==200 and r.json()=={'ok':True},'permitted signed tenant IPN'
  assert trace==[((iid,{'payment_id':'7351','payment_status':'confirmed'}),{})],'exact selected IPN invoice metadata arguments'
  after=dict(db.get_extra_invoice(iid));expected={**invoice,'meta':json.dumps({'payment_id':'7351','payment_status':'confirmed','keep':'preserved','price_usd':2},ensure_ascii=False)}
  expected['updated_at']=after['updated_at']
  assert after==expected and dict(db.get_extra_invoice(other))==sibling,'exact persisted IPN metadata retained keys status sibling'
 finally:db.close()


def test_native_admin_noapay_entry(mini,monkeypatch):
 test_admin_noapay_entry(mini,monkeypatch,"native")

def test_native_signed_nowpayments_ipn(mini,monkeypatch):
 test_signed_nowpayments_ipn(mini,monkeypatch,"native")
