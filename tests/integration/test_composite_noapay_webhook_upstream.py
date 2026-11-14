"""T050fv/fw: real signature, settlement SQL and webhook log before helper boundary.

Only remote invoice transport and the downstream completion boundary are faked.
No claim of downstream provisioning, HTTP dependency resolution or live payment.
"""
import asyncio
import hashlib
import hmac
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini, _shop
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row

SECRET='synthetic-webhook-secret'
TOKEN='synthetic-invoice'


def prepare(m,mp,representation='dict',kind=None,marker='product',status='new',remote='completed',fault=None):
    db=m.main;m.db=db;m.trace=[];m.delivered=[];m.fault=fault
    db.add_or_update_user(5101,'buyer','Buyer')
    m.pid=_shop(db,'Webhook stock',1000,['vless://synthetic'])
    m.other=_shop(db,'Other',2,['vless://other'])
    m.oid=db.create_order(5101,m.pid,900)
    db.set_setting('noapay_webhook_secret',SECRET);db.set_setting('noapay_api_key','synthetic-key')
    db.create_noapay_invoice(TOKEN,'order',m.oid,5101,900,9)
    db.update_noapay_invoice_status(TOKEN,status)
    for name,target in [('get_order',m.oid),('get_product',m.pid)]:
        old=getattr(db,name)
        def get(value,_old=old,_name=name,_target=target):
            row=_old(value)
            if row is None:return None
            data=dict(row)
            if kind is not None and value==_target and marker==('order' if _name=='get_order' else 'product'):data['service_kind']=kind
            return as_row(data,representation)
        mp.setattr(db,name,get)
    for name in ['get_noapay_invoice_by_token','update_noapay_invoice_status','log_webhook_event']:
        old=getattr(db,name)
        def call(*args,_old=old,_name=name,**kwargs):
            m.trace.append(_name)
            if m.fault==_name:raise RuntimeError('synthetic '+_name)
            return _old(*args,**kwargs)
        mp.setattr(db,name,call)
    async def fetch(key,token):
        m.trace.append('remote');assert (key,token)==('synthetic-key',TOKEN)
        if m.fault=='remote':raise m.server.noapay_payment.noapay_client.NoapayError('synthetic remote')
        return {'status':remote,'amount':1,'user_id':9999}
    mp.setattr(m.server.noapay_payment.noapay_client,'get_invoice',fetch)
    async def complete(db,tenant,invoice):
        m.trace.append('complete')
        assert db is m.db and tenant is m.tenant
        m.delivered.append(dict(invoice))
        if m.fault=='complete':raise RuntimeError('synthetic complete')
    mp.setattr(m.server,'_complete_generic_gateway_payment',complete)
    m.tenant=SimpleNamespace(db=db,tenant_id='',bot_token='synthetic')
    m.raw=json.dumps({'invoice_token':TOKEN,'status':'completed','amount':999999,'user_id':9999}).encode()
    m.signature=hmac.new(SECRET.encode(),m.raw,hashlib.sha256).hexdigest()
    m.trace.clear()


def invoke(m):
    class Request:
        headers={'X-Starbot-Signature':m.signature}
        async def body(self):return m.raw
    return asyncio.run(m.server.api_noapay_webhook(Request(),tenant=m.tenant))


def status(m):
    with m.db._get_conn() as c:return c.execute('SELECT status FROM noapay_invoices WHERE invoice_token=?',(TOKEN,)).fetchone()[0]


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('remote,expected,stored',[(None,'not_paid_yet','new'),('pending','not_paid_yet','pending'),('expired','expired','expired'),('rejected','rejected','rejected'),('completed','ok','completed')])
def test_signed_settlement(mini,monkeypatch,representation,kind,remote,expected,stored):
    m=mini;prepare(m,monkeypatch,representation,kind,remote=remote)
    assert invoke(m)=={'status':expected}
    trace=['get_noapay_invoice_by_token','remote','update_noapay_invoice_status','log_webhook_event']
    assert m.trace==trace+(['get_noapay_invoice_by_token','complete'] if expected=='ok' else [])
    assert status(m)==stored
    logs=m.db.get_recent_webhook_logs();assert len(logs)==1
    row=dict(logs[0]);assert (row['gateway'],row['txn_id'],row['verified'],row['status'],row['raw_body'])==('noapay',TOKEN,int(expected=='ok'),'verified_now' if expected=='ok' else expected,m.raw.decode())
    assert len(m.delivered)==int(expected=='ok')
    if m.delivered:assert (m.delivered[0]['ref_id'],m.delivered[0]['user_id'],m.delivered[0]['amount_toman'],m.delivered[0]['status'])==(m.oid,5101,900,'completed')
    assert m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    if expected=='ok':
        m.trace.clear();assert invoke(m)=={'status':'already_delivered'}
        assert m.trace==['get_noapay_invoice_by_token','log_webhook_event'] and len(m.delivered)==1


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('remote',['pending','completed'])
def test_composite_before_settlement(mini,monkeypatch,representation,marker,remote):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,remote=remote);before=dump(m.db)
    error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert m.trace==['get_noapay_invoice_by_token'] and dump(m.db)==before and not m.delivered,'missing T053 Noapay webhook admission before remote/status/log'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit Noapay webhook refusal'


@pytest.mark.parametrize('mode',['invalid','empty','no_secret','malformed','no_token','unknown'])
def test_webhook_auth_lookup(mini,monkeypatch,mode):
    m=mini;prepare(m,monkeypatch)
    if mode=='invalid':m.signature='0'*64
    if mode=='empty':m.signature=''
    if mode=='no_secret':
        m.db.set_setting('noapay_webhook_secret','');monkeypatch.setattr(m.server.noapay_payment,'NOAPAY_WEBHOOK_SECRET','')
    if mode in ('malformed','no_token','unknown'):
        m.raw=b'{' if mode=='malformed' else json.dumps({} if mode=='no_token' else {'invoice_token':'unknown'}).encode()
        m.signature=hmac.new(SECRET.encode(),m.raw,hashlib.sha256).hexdigest()
    if mode=='unknown':assert invoke(m)=={'status':'ignored'}
    else:
        with pytest.raises(HTTPException) as e:invoke(m)
        assert e.value.status_code==(403 if mode in ('invalid','empty','no_secret') else 400)
    assert status(m)=='new' and not m.delivered
    assert m.trace==(['get_noapay_invoice_by_token','log_webhook_event'] if mode=='unknown' else ['log_webhook_event'] if mode in ('invalid','empty','no_secret') else [])
    logs=m.db.get_recent_webhook_logs();assert len(logs)==int(mode in ('invalid','empty','no_secret','unknown'))
    if logs:assert (logs[0]['verified'],logs[0]['status'])==(0,'ignored' if mode=='unknown' else 'invalid_signature')


@pytest.mark.parametrize('fault',['remote','update_noapay_invoice_status','log_webhook_event','complete','get_noapay_invoice_by_token'])
def test_fault_retry_ordering(mini,monkeypatch,fault):
    m=mini;prepare(m,monkeypatch,fault=fault)
    if fault=='remote':assert invoke(m)=={'status':'error:synthetic remote'}
    else:
        with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    prefix=['get_noapay_invoice_by_token','remote','update_noapay_invoice_status','log_webhook_event','get_noapay_invoice_by_token','complete']
    expected=prefix[:prefix.index(fault)+1] if fault!='remote' else ['get_noapay_invoice_by_token','remote','log_webhook_event']
    assert m.trace==expected
    completed=fault in ('log_webhook_event','complete')
    assert status(m)==('completed' if completed else 'new')
    assert len(m.delivered)==int(fault=='complete')
    assert len(m.db.get_recent_webhook_logs())==int(fault in ('remote','complete'))
    m.fault=None;m.trace.clear();m.delivered.clear()
    assert invoke(m)=={'status':'already_delivered' if completed else 'ok'}
    assert m.trace==(['get_noapay_invoice_by_token','log_webhook_event'] if completed else prefix)
    assert len(m.delivered)==int(not completed)
