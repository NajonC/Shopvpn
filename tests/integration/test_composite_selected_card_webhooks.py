"""R61: matched tenant SMS and signed owned status bind typed ref before their effects."""
import asyncio,json
import httpx,pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.characterization.test_unsupported_surfaces import mini,_reseller,_init_data,TENANT_TOKEN
from tests.integration.test_composite_selected_signed_webhooks import typed_seed,USER,NEGATIVES,CONTROLS
from tests.integration.test_composite_ai_catalog_legacy import dump
CASES=[(e,m) for e in ('sms','status') for m in (*NEGATIVES,*CONTROLS,*(('invalid_signature','foreign_owner') if e=='status' else ()))]

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_card_webhook(mini,monkeypatch,caplog,entry,mode):
 db=_reseller(mini.main,mini.rd)
 try:
  c=typed_seed(db,monkeypatch,'custom_target' if mode in ('invalid_signature','foreign_owner') else mode);events=[];reads=[]
  if mode=='foreign_owner':
   with db._get_conn() as conn:
    conn.execute('UPDATE orders SET user_id=? WHERE id=?',(USER+1,c.oid));conn.execute('UPDATE custom_configs SET user_id=? WHERE id=?',(USER+1,c.cc))
  card=db.create_card_to_card_card('synthetic-card','Synthetic','Synthetic')
  create=db.create_card_to_card_invoice
  other=create(card,'wallet_topup',999,USER,700,1044,'2099-01-01T00:00:00');third=create(card,'wallet_topup',999,USER+1,700,1055,'2099-01-01T00:00:00')
  stale=entry=='status' and mode=='custom_purchase_legacy'
  iid=create(card,c.kind,c.ref,USER+1 if mode=='foreign_owner' else USER,900,1023,'2000-01-01T00:00:00' if stale else '2099-01-01T00:00:00');assert iid!=c.ref
  stored_status='completed' if mode=='pool_legacy' and entry=='status' else 'manual_review' if mode=='fixed_legacy' and entry=='status' else 'pending'
  if stored_status!='pending':
   with db._get_conn() as conn:conn.execute('UPDATE card_to_card_invoices SET status=? WHERE id=?',(stored_status,iid))
  main_card=mini.main.create_card_to_card_card('other-tenant-card','Other','Other');mini.main.create_card_to_card_invoice(main_card,'order',c.ref,USER,900,1023,'2099-01-01T00:00:00')
  db.set_setting('card_to_card_sms_webhook_token','synthetic-token');db.set_setting('card_to_card_sms_amount_unit','rial')
  if entry=='status' and mode=='custom_target':db.add_or_update_user(USER,f'u{USER}','U')
  read=db.get_card_to_card_invoice;invoice=dict(read(iid));siblings=[dict(read(x)) for x in (other,third)];before=dump(db);main_before=dump(mini.main)
  for name in ('add_or_update_user','expire_stale_card_to_card_invoices','complete_card_to_card_invoice','log_webhook_event'):
   actual=getattr(database.Database,name)
   def observe(self,*a,_name=name,_fn=actual,**kw):
    events.append((_name,self.db_path,a,kw,dict(read(iid))))
    return _fn(self,*a,**kw)
   monkeypatch.setattr(database.Database,name,observe)
  original_read=database.Database.get_card_to_card_invoice
  def get(self,*a,**kw):
   row=original_read(self,*a,**kw)
   if self.db_path==db.db_path:reads.append((a,dict(row) if row else None,[e[0] for e in events]))
   return row
  monkeypatch.setattr(database.Database,'get_card_to_card_invoice',get)
  actual_match=mini.server.card_to_card_payment.match_and_complete
  def match(d,*a,**kw):events.append(('match',d.db_path,a,kw,dict(read(iid))));return actual_match(d,*a,**kw)
  monkeypatch.setattr(mini.server.card_to_card_payment,'match_and_complete',match)
  async def handoff(d,tenant,row):events.append(('handoff',d.db_path,tenant.tenant_id,dict(row),[dict(x) for x in d.get_recent_webhook_logs()]))
  monkeypatch.setattr(mini.server,'_complete_generic_gateway_payment',handoff)
  body={'matched_amount':'۱۰٬۲۳۰','sender':'synthetic-bank','body':'synthetic SMS','device_id':'synthetic-device'}
  headers={'X-Webhook-Token':'synthetic-token'} if entry=='sms' else {'X-Init-Data':_init_data(TENANT_TOKEN,USER)}
  if mode=='invalid_signature':headers={'X-Init-Data':_init_data('wrong:synthetic',USER)}
  async def invoke():
   async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mini.server.app,raise_app_exceptions=False),base_url='http://miniapp.test') as client:
    return await client.post('/api/webhooks/sms-forwarder?b=1',json=body,headers=headers) if entry=='sms' else await client.get(f'/api/card-auto-invoice/{iid}/status?b=1',headers=headers)
  response=asyncio.run(invoke());assert response.status_code!=500,'unexpected selected card HTTP500'
  assert dump(mini.main)==main_before,'selected card exact actual tenant preserved'
  if mode in NEGATIVES:
   assert dump(db)==before and not events,'selected card admission before auth sequence expiry match status log publication'
   reason='composite_unsupported' if entry=='sms' else 'Composite Mini App retrieval is unsupported'
   assert response.status_code==403 and response.json()=={'detail':reason},'explicit selected card refusal after valid authentication ownership'
   assert not any(x in response.text+caplog.text for x in ('SECRET-custom','https://secret','synthetic-token')),'selected card secret-free refusal'
   return
  if mode in ('invalid_signature','foreign_owner'):
   expected=401 if mode=='invalid_signature' else 404
   assert response.status_code==expected and 'composite' not in response.text.lower(),'selected signed status invalid signature foreign owner opaque'
   assert [e[0] for e in events]==([] if mode=='invalid_signature' else ['add_or_update_user']),'selected signed status invalid ownership no business effects'
   if mode=='invalid_signature':assert dump(db)==before,'selected signed status invalid signature no auth write'
   return
  assert response.status_code==200,'selected card exact permitted response'
  after=dict(read(iid));expected={**invoice}
  if entry=='status':
   if stale:expected.update(status='manual_review',updated_at=after['updated_at'])
   assert after==expected and [dict(read(x)) for x in (other,third)]==siblings,'selected signed status exact invoice expiry amount owner siblings'
   assert response.json()=={'status':expected['status'],'amount_toman':1023},'selected signed status exact status amount publication'
   assert [e[0] for e in events]==['add_or_update_user','expire_stale_card_to_card_invoices'],'selected signed status exactly one auth upsert then expiry'
   assert events[0][1:4]==(db.db_path,(USER,f'u{USER}','U'),{}) and events[1][1:4]==(db.db_path,(),{}),'selected signed status exact auth user tenant expiry arguments'
   assert reads[-1]==((iid,),after,['add_or_update_user','expire_stale_card_to_card_invoices']),'selected signed status re-read exact invoice after expiry before publication'
  else:
   expected.update(status='completed',matched_sender='synthetic-bank',matched_body='synthetic SMS',matched_device_id='synthetic-device',updated_at=after['updated_at'])
   assert after==expected and [dict(read(x)) for x in (other,third)]==siblings,'selected SMS exact matched invoice state metadata amount owner siblings'
   assert response.json()=={'status':'ok'},'selected SMS exact success result'
   assert [e[0] for e in events]==['match','expire_stale_card_to_card_invoices','complete_card_to_card_invoice','log_webhook_event','handoff'],'selected SMS match expiry completion log handoff order'
   assert events[0][1:]==(db.db_path,(1023,),{'sender':'synthetic-bank','body':'synthetic SMS','device_id':'synthetic-device'},invoice),'selected SMS exact normalized amount metadata matcher tenant'
   assert events[1][1:4]==(db.db_path,(),{}) and events[2][1:4]==(db.db_path,(iid,),{'sender':'synthetic-bank','body':'synthetic SMS','device_id':'synthetic-device'}),'selected SMS exact expiry completion id arguments'
   log={'gateway':'card_to_card_sms','txn_id':str(iid),'verified':True,'status':'matched','raw_body':json.dumps(body,ensure_ascii=False)}
   assert events[3][1:]==(db.db_path,(),log,after),'selected SMS exact matched log after persisted completion'
   assert events[4][1:4]==(db.db_path,'1',after),'selected SMS exact selected invoice owner recipient tenant handoff'
   assert len(events[4][4])==1 and all(events[4][4][0][k]==v for k,v in log.items()),'selected SMS actual matched log before handoff'
  # Normalize only specified accepted auth/selected-invoice/log effects, then compare every SQL row/history/sequence.
  with db._get_conn() as conn:
   if entry=='status':
    conn.execute('UPDATE users SET username=?,first_name=? WHERE telegram_id=?',('buyer','Buyer',USER));seq=[x for x in before if 'INSERT INTO "sqlite_sequence" VALUES(\'users\'' in x]
    # Capture sequence from pre-request dump rather than hard-coding a current counter.
    import re
    value=re.search(r"VALUES\('users',(\d+)\)",seq[0]).group(1);conn.execute("UPDATE sqlite_sequence SET seq=? WHERE name='users'",(int(value),))
   else:conn.execute('DELETE FROM payment_webhook_logs');conn.execute("DELETE FROM sqlite_sequence WHERE name='payment_webhook_logs'")
   conn.execute('UPDATE card_to_card_invoices SET status=?,matched_sender=?,matched_body=?,matched_device_id=?,updated_at=? WHERE id=?',(invoice['status'],invoice['matched_sender'],invoice['matched_body'],invoice['matched_device_id'],invoice['updated_at'],iid))
  assert dump(db)==before,'selected card unrelated SQL history sequence preserved'
 finally:db.close()
