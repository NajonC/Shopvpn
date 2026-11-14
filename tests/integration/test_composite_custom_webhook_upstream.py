"""T050gb/gc: real custom webhook auth/parser/lookup/status/wrapper SQL.

Only downstream generic helper and absent admin notification recipients synthetic.
Supplied resolved mainstore tenant; not HTTP authority or actual provisioning proof.
"""
import asyncio,hashlib,hmac,json
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini,_shop
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row


def prepare(m,mp,representation='dict',kind=None,marker='product',outcome='paid',fault=None,initial='new',invoice_kind='order'):
    m.db=m.main;db=m.db;m.trace=[];m.calls=[];m.fault=fault
    db.add_or_update_user(5101,'buyer','Buyer');m.pid=_shop(db,'Custom webhook',1000,['vless://synthetic']);m.oid=db.create_order(5101,m.pid,900)
    config={'credentials':{'secret':'synthetic-key'},'webhook_auth':{'mode':'hmac_sha256','header_name':'X-Signature','secret_field':'secret'},'webhook_mapping':{'txn_id_path':'body.txn','status_path':'body.status','success_values':[] if outcome=='unmapped' else ['paid'],'amount_path':'body.amount'},'amount_tolerance_percent':1}
    m.gid=db.create_custom_gateway('synthetic','Synthetic',config,enabled=True)
    m.iid=db.create_custom_gateway_invoice(m.gid,'synthetic-txn',invoice_kind,m.oid,5101,900)
    m.sibling=db.create_custom_gateway_invoice(m.gid,'sibling-txn','order',m.oid,5101,17)
    db.set_custom_gateway_invoice_gateway_ref(m.iid,'synthetic-ref');db.update_custom_gateway_invoice_status(m.iid,initial)
    for name,target in [('get_order',m.oid),('get_product',m.pid)]:
        old=getattr(db,name)
        def get(value,_old=old,_name=name,_target=target):
            row=_old(value)
            if row is None:return None
            data=dict(row)
            if kind is not None and value==_target and marker==('order' if _name=='get_order' else 'product'):data['service_kind']=kind
            return as_row(data,representation)
        mp.setattr(db,name,get)
    for name,label in [('log_webhook_event','log'),('update_custom_gateway_invoice_status','status')]:
        old=getattr(db,name)
        def call(*a,_old=old,_label=label,**kw):
            m.trace.append(_label)
            if m.fault==_label:raise RuntimeError('synthetic '+_label)
            return _old(*a,**kw)
        mp.setattr(db,name,call)
    mp.setattr(db,'list_admins',lambda:[])
    m.tenant=SimpleNamespace(db=db,tenant_id='',bot_token='synthetic')
    async def helper(db,tenant,invoice):
        m.trace.append('helper');assert db is m.db and tenant is m.tenant
        assert status(m)=='completed';m.calls.append(dict(invoice))
        if m.fault=='helper':raise RuntimeError('synthetic helper')
    mp.setattr(m.server,'_complete_generic_gateway_payment',helper)
    m.body={'txn':'synthetic-txn','status':'bad' if outcome=='failed' else 'paid','amount':890 if outcome=='low' else 891};m.query={}


def invoke(m,valid=True,raw=None):
    payload=json.dumps(m.body).encode() if raw is None else raw
    signature=hmac.new(b'synthetic-key',payload,hashlib.sha256).hexdigest() if valid else 'invalid'
    async def body():return payload
    async def form():return {}
    request=SimpleNamespace(body=body,form=form,query_params=m.query,headers={'X-Signature':signature})
    return asyncio.run(m.server.api_custom_gateway_webhook('synthetic',request,m.tenant))
def status(m):return m.db.get_custom_gateway_invoice(m.iid)['status']
def logs(m):
    with m.db._get_conn() as c:return [dict(r) for r in c.execute('SELECT * FROM payment_webhook_logs ORDER BY id')]


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('outcome',['paid','failed','unmapped','low'])
def test_custom_webhook_lifecycle(mini,monkeypatch,representation,kind,outcome):
    m=mini;prepare(m,monkeypatch,representation,kind,outcome=outcome)
    assert invoke(m)=={'status':'ok'}
    expected='completed' if outcome=='paid' else 'pending' if outcome=='unmapped' else 'failed'
    assert status(m)==expected
    assert m.trace==(['log','status','helper'] if outcome=='paid' else ['log','log','status'] if outcome=='low' else ['log','status'])
    assert len(m.calls)==int(outcome=='paid')
    if m.calls:assert (m.calls[0]['user_id'],m.calls[0]['ref_id'],m.calls[0]['amount_toman'],m.calls[0]['status'])==(5101,m.oid,900,'new')
    ls=logs(m);assert [l['status'] for l in ls]==(['True','amount_mismatch'] if outcome=='low' else ['False' if outcome=='failed' else 'None' if outcome=='unmapped' else 'True'])
    assert all(l['gateway']=='custom:synthetic' and l['txn_id']=='synthetic-txn' and l['verified']==1 and json.loads(l['raw_body'])==m.body for l in ls)
    assert m.db.get_custom_gateway_invoice(m.sibling)['status']=='new' and m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    m.trace.clear();m.calls.clear();assert invoke(m)=={'status':'ok'} and status(m)==expected
    assert m.trace==(['log'] if outcome=='paid' else ['log','log','status'] if outcome=='low' else ['log','status']) and not m.calls


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('outcome',['paid','failed','unmapped'])
def test_custom_webhook_composite_before_log(mini,monkeypatch,representation,marker,outcome):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,outcome);before=dump(m.db);error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 custom webhook before log/status/wrapper'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit custom webhook refusal'


@pytest.mark.parametrize('control',['invalid_auth','unknown','gateway_ref','query_txn','no_amount','malformed'])
def test_custom_webhook_controls(mini,monkeypatch,control):
    m=mini;prepare(m,monkeypatch)
    if control=='unknown':m.body['txn']='unknown'
    if control=='gateway_ref':m.body['txn']='synthetic-ref'
    if control=='query_txn':m.body['txn']='unknown';m.query={'txn':'synthetic-txn'}
    if control=='no_amount':del m.body['amount']
    if control=='invalid_auth':
        with pytest.raises(HTTPException) as e:invoke(m,False)
        assert e.value.status_code==401 and m.trace==['log'] and logs(m)[-1]['verified']==0 and status(m)=='new' and not m.calls
    else:
        result=invoke(m,raw=b'{' if control=='malformed' else None)
        if control in ['unknown','malformed']:
            assert result=={'status':'ignored'} and m.trace==['log'] and status(m)=='new' and not m.calls and logs(m)[-1]['status']=='ignored'
        else:
            assert result=={'status':'ok'} and m.trace==['log','status','helper'] and status(m)=='completed' and len(m.calls)==1
            assert logs(m)[-1]['txn_id']==m.body['txn']


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('initial',['new','pending'])
@pytest.mark.parametrize('fault',['log','status','helper'])
def test_custom_webhook_fault_retry(mini,monkeypatch,representation,initial,fault):
    m=mini;prepare(m,monkeypatch,representation,fault=fault,initial=initial)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    sequence=['log','status','helper'];assert m.trace==sequence[:sequence.index(fault)+1]
    assert status(m)==('completed' if fault=='helper' else initial)
    assert len(logs(m))==int(fault!='log')
    m.fault=None;m.trace.clear();m.calls.clear()
    assert invoke(m)=={'status':'ok'} and status(m)=='completed'
    assert m.trace==(['log'] if fault=='helper' else sequence) and len(m.calls)==int(fault!='helper')


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('invoice_kind',['wallet_topup','unknown'])
def test_custom_webhook_unrelated_kind(mini,monkeypatch,representation,invoice_kind):
    m=mini;prepare(m,monkeypatch,representation,'composite','order',invoice_kind=invoice_kind)
    assert invoke(m)=={'status':'ok'} and m.trace==['log','status','helper'] and m.calls[0]['kind']==invoice_kind
