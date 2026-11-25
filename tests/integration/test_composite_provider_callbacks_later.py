"""R31/R32: actual HTTP webhook entries, valid tenant/auth and selected compact L.

Real provider verification, SQL, log, settlement and notification construction;
only remote provider IO and Telegram transport are replaced with offline seams.
"""
import asyncio
import hashlib
import hmac
import json
import httpx
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import _load_miniapp, MAIN_TOKEN
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker
from tests.integration.test_composite_settlement_wrappers_later import dump


@pytest.mark.parametrize('entry', ['abangateway', 'blupal', 'plisio'])
@pytest.mark.parametrize('marker', ['later', 'legacy', None, 'unrelated', 'nonfixed'])
def test_callbacks_later(initial_supply, monkeypatch, entry, marker):
    c=initial_supply;req=produced(c);rid=req['id'];c.stored_rid=rid
    c.db.set_reseller_request_status(rid,'awaiting_payment',price_toman=120000)
    sibling=c.db.create_reseller_request(6102,0,'Untouched',tier_code='vip')
    c.db.set_reseller_request_status(sibling,'awaiting_payment')
    select_marker(c,marker)
    if marker=='nonfixed':
        c.db.set_reseller_request_status(rid,'awaiting_payment',supply_model='volume_credit',supply_product_id=None,supply_qty=None,request_text='Freeform request')
        with c.db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?",(rid,))
            conn.execute("UPDATE products SET service_kind='composite'")
    oid=c.db.create_order(6102,c.decoy,999);assert oid==rid
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(oid,))
    c.db.add_wallet_credit(OWNER,777);c.db.add_wallet_credit(6102,888)
    gateway='crypto' if entry=='plisio' else entry
    create=getattr(c.db,'create_'+gateway+'_invoice');get=getattr(c.db,'get_'+gateway+'_invoice')
    other=create('sibling-external','reseller_request',sibling,6102,444,4440)
    iid=create('selected-external','reseller_request',rid,6102,120000,1200000)
    invoice=dict(get(iid));old_other=dict(get(other));assert iid!=rid and invoice['user_id']!=OWNER
    c.db.set_setting(entry+'_api_key','synthetic-callback-key')
    server=_load_miniapp(c.tmp)
    monkeypatch.setattr(server,'main_db',c.db);monkeypatch.setattr(server,'BOT_TOKEN',MAIN_TOKEN)
    assert server.get_tenant('').db is c.db and server.get_tenant('').bot_token==MAIN_TOKEN
    # No dependency override: the actual get_tenant binding accepts b=0. These
    # webhooks do not require Telegram initData. Plisio authenticates real HMAC;
    # Aban/BluPal authenticate provider state with the tenant's stored API key.
    trace=['entry'];verifiers=[];remotes=[];lookups=[];logs=[];handoffs=[];sent=[];settlements=[]
    def snapshot():return (dict(get(iid)),dict(c.db.get_reseller_request(rid)),[dict(r) for r in c.db.get_recent_webhook_logs()])
    lookup_name='get_crypto_invoice_by_txn' if entry=='plisio' else 'get_'+entry+'_invoice_by_invoice_id'
    old_lookup=getattr(c.db,lookup_name)
    def lookup(*a,**kw):
        trace.append('lookup');lookups.append((a,kw,snapshot()));return old_lookup(*a,**kw)
    monkeypatch.setattr(c.db,lookup_name,lookup)
    if entry!='plisio':
        payment=getattr(server,entry+'_payment');real_verify=payment.try_verify_and_finalize
        async def verifier(db,selected):
            trace.append('verify');verifiers.append((db,dict(selected),snapshot()));return await real_verify(db,selected)
        monkeypatch.setattr(payment,'try_verify_and_finalize',verifier)
        client=getattr(payment,entry+'_client')
        async def remote(*a,**kw):
            trace.append('remote');remotes.append(('remote',a,kw));return {'status':'paid' if entry=='abangateway' else 'PAID'}
        monkeypatch.setattr(client,'get_invoice',remote)
        if entry=='abangateway':
            async def remote_verify(*a,**kw):
                trace.append('remote_verify');remotes.append(('remote_verify',a,kw));return {}
            monkeypatch.setattr(client,'verify_invoice',remote_verify)
    else:
        real_auth=server.plisio_client.verify_callback
        def auth(*a,**kw):
            trace.append('auth');return real_auth(*a,**kw)
        monkeypatch.setattr(server.plisio_client,'verify_callback',auth)
    real_log=c.db.log_webhook_event
    def log(*a,**kw):
        trace.append('log');logs.append((a,kw,snapshot()));return real_log(*a,**kw)
    monkeypatch.setattr(c.db,'log_webhook_event',log)
    status_name='claim_blupal_invoice' if entry=='blupal' else 'update_'+gateway+'_invoice_status'
    real_status=getattr(c.db,status_name)
    def status(*a,**kw):trace.append('status');return real_status(*a,**kw)
    monkeypatch.setattr(c.db,status_name,status)
    real_handoff=server._complete_reseller_gateway_payment
    async def handoff(db,tenant,selected):
        trace.append('handoff');handoffs.append((db,tenant,dict(selected),snapshot()));return await real_handoff(db,tenant,selected)
    monkeypatch.setattr(server,'_complete_reseller_gateway_payment',handoff)
    real_settle=c.db.complete_reseller_request_gateway_payment
    def settle(*a,**kw):
        trace.append('settle');settlements.append((a,kw,snapshot()));return real_settle(*a,**kw)
    monkeypatch.setattr(c.db,'complete_reseller_request_gateway_payment',settle)
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):return False
        async def post(self,url,json):
            trace.append('notify');sent.append((url,json,snapshot()))
    monkeypatch.setattr(server.aiohttp,'ClientSession',Session)
    if entry=='plisio':
        payload={'txn_id':'selected-external','status':'completed','currency':'USDT_TRX','order_name':'نمایندگی مصنوعی'}
        payload['verify_hash']=hmac.new(b'synthetic-callback-key',json.dumps(payload,separators=(',',':'),ensure_ascii=False).encode(),hashlib.sha1).hexdigest()
    else:
        # Distinct real extraction: Aban body ID, BluPal accepted query fallback.
        payload={'invoice_id':'selected-external'} if entry=='abangateway' else {'status':'untrusted'}
    url='/api/webhooks/'+entry+'?b=0'+('&invoice_id=selected-external' if entry=='blupal' else '')
    before=dump(c.db);request_before=dict(c.db.get_reseller_request(rid))
    async def invoke():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app,raise_app_exceptions=True),base_url='http://miniapp.test') as client:
            return await client.post(url,json=payload)
    response=asyncio.run(invoke())
    if marker=='later':
        allowed=['entry','auth'] if entry=='plisio' else ['entry','lookup']
        assert trace==allowed and dump(c.db)==before, 'composite later callback reached verification/log/status/settlement'
        assert response.status_code==403 and response.json()=={'detail':'composite_unsupported'}, 'explicit later callback composite reason'
        return
    assert response.status_code==200 and response.json()=={'status':'ok'}, 'permitted callback remains allowed'
    assert len(handoffs)==1 and handoffs[0][0] is c.db and handoffs[0][1].db is c.db and handoffs[0][1].bot_token==MAIN_TOKEN and handoffs[0][2]==invoice, 'exact selected callback invoice tenant handoff'
    hs=handoffs[0][3]
    assert hs[0]['status']=='completed' and hs[1]['status']=='awaiting_payment' and len(hs[2])==1, 'provider completion and committed log precede actual handoff'
    assert len(logs)==1 and logs[0][2][0]['status']==('new' if entry=='plisio' else 'completed') and logs[0][2][1]['status']=='awaiting_payment', 'permitted log has exact provider status before settlement'
    expected_status='completed' if entry=='plisio' else 'verified_now'
    assert {k:hs[2][0][k] for k in ['gateway','txn_id','verified','status','error','raw_body']}=={'gateway':entry,'txn_id':'selected-external','verified':1,'status':expected_status,'error':None,'raw_body':json.dumps(payload,ensure_ascii=False)}, 'exact persisted verified callback log data'
    assert lookups and all(a==('selected-external',) and kw=={} for a,kw,_ in lookups), 'actual external callback invoice lookup'
    if entry=='plisio':
        assert lookups[0][2][0]['status']=='new' and len(lookups[0][2][2])==1, 'permitted Plisio log precedes current lookup'
        assert get(iid)['currency']=='USDT_TRX', 'exact selected callback currency'
    else:
        assert verifiers==[(c.db,invoice,(invoice,request_before,[]))], 'actual verifier selected invoice before effects'
        expected_remote=[('remote',('synthetic-callback-key','selected-external'),{})]
        if entry=='abangateway':expected_remote.append(('remote_verify',('synthetic-callback-key','selected-external'),{}))
        assert remotes==expected_remote, 'actual provider remote key and external invoice'
    assert len(settlements)==1 and settlements[0][:2]==((rid,),{}), 'exact selected reseller callback settlement'
    row=dict(c.db.get_reseller_request(rid))
    assert (row['user_id'],row['status'],row['tier_code'])==(OWNER,'awaiting_bot_info','gold'), 'selected callback request status owner tier'
    assert len(sent)==1 and sent[0][2][0]['status']=='completed' and sent[0][2][1]==row and len(sent[0][2][2])==1, 'callback selected SQL and log committed before notice'
    text='✅ پرداخت هزینه 🥇 طلایی تایید شد!\n\nحالا توکن بات نمایندگی خودتان را از @BotFather ارسال کنید تا فعال‌سازی ادامه پیدا کند:'
    assert sent[0][:2]==(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'chat_id':OWNER,'text':text,'reply_markup':{'inline_keyboard':[[{'text':'🚀 ادامه فعال‌سازی نمایندگی','callback_data':f'resreq_continue:{rid}'}]]}}), 'exact callback requester token and continuation'
    expected_trace=['entry','auth','log','lookup','status'] if entry=='plisio' else ['entry','lookup','verify','remote']+(['remote_verify'] if entry=='abangateway' else [])+['status','log']
    assert trace==expected_trace+['handoff','settle','notify'], 'actual entry verification log settlement publication order'
    after=dump(c.db)
    assert {k:v for k,v in before.items() if k not in (gateway+'_invoices','reseller_requests','payment_webhook_logs','sqlite_sequence')}=={k:v for k,v in after.items() if k not in (gateway+'_invoices','reseller_requests','payment_webhook_logs','sqlite_sequence')}, 'unrelated callback order wallet and tables retained'
    # Compare selected-table siblings and exact retained columns independently.
    assert dict(get(other))==old_other, 'unrelated callback invoice retained'
    with c.db._get_conn() as conn:
        columns=[r[1] for r in conn.execute('PRAGMA table_info(reseller_requests)')]
    mutable={columns.index('status'),columns.index('updated_at')}
    assert all(a==b if a[0]!=rid else all(x==y for i,(x,y) in enumerate(zip(a,b)) if i not in mutable) for a,b in zip(before['reseller_requests'],after['reseller_requests'])), 'callback sibling and selected request fields retained'
    with c.db._get_conn() as conn:
        invoice_columns=[r[1] for r in conn.execute('PRAGMA table_info('+gateway+'_invoices)')]
    invoice_mutable={invoice_columns.index(k) for k in ('status','updated_at','currency') if k in invoice_columns}
    assert len(before[gateway+'_invoices'])==len(after[gateway+'_invoices']) and all(a==b if a[0]!=iid else all(x==y for i,(x,y) in enumerate(zip(a,b)) if i not in invoice_mutable) for a,b in zip(before[gateway+'_invoices'],after[gateway+'_invoices'])), 'callback invoice retained fields and siblings'
    assert [r for r in before['sqlite_sequence'] if r[0]!='payment_webhook_logs']==[r for r in after['sqlite_sequence'] if r[0]!='payment_webhook_logs'], 'callback unrelated sequences retained'
