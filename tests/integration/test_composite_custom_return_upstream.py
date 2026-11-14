"""T050gd/ge: real return caller, engine rendering/parsing and wrapper SQL.
Synthetic HTTP transport and downstream fulfillment; supplied resolved tenant.
"""
import asyncio
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests.integration.test_composite_custom_webhook_upstream import prepare as base, status, logs
from tests.characterization.test_unsupported_surfaces import mini
from tests.integration.test_composite_ai_catalog_legacy import dump


def prepare(m,mp,representation='dict',kind=None,marker='product',outcome='paid',fault=None,initial='new',invoice_kind='order',verify=True):
    base(m,mp,representation,kind,marker,fault=fault,initial=initial,invoice_kind=invoice_kind)
    config={'verify_enabled':verify,'amount_currency':'rial','amount_multiplier':2,'amount_tolerance_percent':1,
      'verify_request':{'url':'https://synthetic.invalid/{tenant_id}/verify','body':{'amount':'{amount}','toman':'{amount_toman}','ref':'{gateway_ref}','txn':'{order_id}','query':'{query.code}'}},
      'verify_response':{'status_path':'result.state','success_values':['paid'],'amount_path':'result.amount'}}
    import json
    with m.db._get_conn() as c:c.execute('UPDATE custom_gateways SET config_json=? WHERE id=?',(json.dumps(config),m.gid));c.commit()
    m.outcome=outcome;m.requests=[]
    async def transport(method,url,headers,body_type,body):
        m.trace.append('remote');m.requests.append((method,url,headers,body_type,body))
        if m.fault=='remote':raise RuntimeError('synthetic remote')
        if m.outcome=='engine_error':raise m.server.payment_engine.PaymentEngineError('synthetic engine')
        return {'result':{'state':'failed' if m.outcome=='failed' else 'paid','amount':890 if m.outcome=='low' else None if m.outcome=='missing' else 891}}
    mp.setattr(m.server.payment_engine,'_http_request',transport)
    original=m.server.custom_gateway_payment.compute_send_amount
    async def compute(*args):
        m.trace.append('compute')
        if m.fault=='compute':raise RuntimeError('synthetic compute')
        if m.outcome=='fallback':raise m.server.custom_gateway_payment.CustomGatewayPaymentError('synthetic unavailable rate')
        return await original(*args)
    mp.setattr(m.server.custom_gateway_payment,'compute_send_amount',compute)


def invoke(m,txn='synthetic-txn'):
    return asyncio.run(m.server.api_custom_gateway_return('synthetic',SimpleNamespace(query_params={'code':'synthetic-code'}),txn,m.tenant))
def text(response):return response.body.decode()


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('outcome',['paid','failed','low','missing','fallback','engine_error'])
def test_return_lifecycle(mini,monkeypatch,representation,kind,outcome):
    m=mini;prepare(m,monkeypatch,representation,kind,outcome=outcome)
    r=invoke(m);good=outcome in ['paid','missing','fallback']
    assert r.status_code==200 and ('پرداخت شما تایید شد' in text(r))==good
    assert status(m)==('completed' if good else 'failed')
    assert m.trace==['compute','remote','status']+(['helper'] if good else []) and not logs(m)
    if outcome=='low':assert 'هم‌خوانی ندارد' in text(r)
    if outcome=='engine_error':assert 'synthetic engine' in text(r)
    else:
        method,url,headers,body_type,body=m.requests[0]
        assert (method,url,headers,body_type)==('POST','https://synthetic.invalid/main/verify',{},'json')
        assert body=={'amount':'900' if outcome=='fallback' else '18000','toman':'900','ref':'synthetic-ref','txn':'synthetic-txn','query':'synthetic-code'}
    assert len(m.calls)==int(good)
    if good:assert (m.calls[0]['status'],m.calls[0]['amount_toman'],m.calls[0]['user_id'],m.calls[0]['ref_id'])==('new',900,5101,m.oid)
    assert m.db.get_custom_gateway_invoice(m.sibling)['status']=='new' and m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    m.trace.clear();m.calls.clear();invoke(m)
    assert m.trace==['compute','remote']+([] if good else ['status']) and not m.calls


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('verify',[True,False])
def test_return_composite_before_verify(mini,monkeypatch,representation,marker,verify):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,verify=verify);before=dump(m.db);error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 custom return before compute/remote/status/wrapper'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit custom return refusal'


@pytest.mark.parametrize('initial',['new','pending','completed','failed'])
def test_return_without_verify(mini,monkeypatch,initial):
    m=mini;prepare(m,monkeypatch,verify=False,initial=initial)
    r=invoke(m);good=initial=='completed'
    assert status(m)==('completed' if good else 'failed') and ('پرداخت شما تایید شد' in text(r))==good
    assert m.trace==([] if good else ['status']) and not m.calls and not m.requests and not logs(m)


@pytest.mark.parametrize('txn',['','unknown','synthetic-ref'])
def test_return_unknown_txn(mini,monkeypatch,txn):
    m=mini;prepare(m,monkeypatch);before=dump(m.db)
    r=invoke(m,txn);assert r.status_code==404 and 'فاکتور پیدا نشد' in text(r) and not m.trace and dump(m.db)==before


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('initial',['new','pending'])
@pytest.mark.parametrize('fault',['compute','remote','status','helper'])
def test_return_fault_retry(mini,monkeypatch,representation,initial,fault):
    m=mini;prepare(m,monkeypatch,representation,fault=fault,initial=initial)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    seq=['compute','remote','status','helper'];assert m.trace==seq[:seq.index(fault)+1]
    assert status(m)==('completed' if fault=='helper' else initial) and not logs(m)
    m.fault=None;m.trace.clear();m.calls.clear();r=invoke(m)
    assert r.status_code==200 and status(m)=='completed'
    assert m.trace==(['compute','remote'] if fault=='helper' else seq) and len(m.calls)==int(fault!='helper')


@pytest.mark.parametrize('invoice_kind',['wallet_topup','unknown'])
def test_return_unrelated_kind(mini,monkeypatch,invoice_kind):
    m=mini;prepare(m,monkeypatch,kind='composite',marker='order',invoice_kind=invoice_kind)
    assert invoke(m).status_code==200 and m.trace==['compute','remote','status','helper'] and m.calls[0]['kind']==invoice_kind
