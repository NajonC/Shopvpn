"""T050fx/fy: independent custom completion before its status SQL/direct helper.

Supplied invoice and resolved tenant. Downstream completion spy pins the boundary;
no upstream remote verification, provisioning or HTTP authority closure claimed.
"""
import asyncio
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini, _shop
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row


def prepare(m,mp,representation='dict',kind=None,marker='product',initial='new',fault=None,invoice_kind='order'):
    m.db=m.main;db=m.db;m.trace=[];m.calls=[];m.fault=fault
    db.add_or_update_user(5101,'buyer','Buyer')
    m.pid=_shop(db,'Custom completion',1000,['vless://synthetic'])
    m.other=_shop(db,'Other',3,['vless://other'])
    m.oid=db.create_order(5101,m.pid,900)
    m.iid=db.create_custom_gateway_invoice(71,'synthetic-transaction',invoice_kind,m.oid,5101,900)
    m.sibling=db.create_custom_gateway_invoice(72,'synthetic-sibling','order',m.oid,5101,17)
    db.update_custom_gateway_invoice_status(m.iid,initial)
    for name,target in [('get_order',m.oid),('get_product',m.pid)]:
        old=getattr(db,name)
        def get(value,_old=old,_name=name,_target=target):
            row=_old(value)
            if row is None:return None
            data=dict(row)
            if kind is not None and value==_target and marker==('order' if _name=='get_order' else 'product'):data['service_kind']=kind
            return as_row(data,representation)
        mp.setattr(db,name,get)
    old=db.update_custom_gateway_invoice_status
    def update(iid,status):
        m.trace.append(('status',iid,status))
        if m.fault=='status':raise RuntimeError('synthetic status')
        return old(iid,status)
    mp.setattr(db,'update_custom_gateway_invoice_status',update)
    m.tenant=SimpleNamespace(db=db,tenant_id='',bot_token='synthetic')
    async def complete(db,tenant,invoice):
        m.trace.append(('helper',invoice['id']))
        assert db is m.db and tenant is m.tenant
        assert status(m)=='completed'
        m.calls.append(dict(invoice))
        if m.fault=='helper':raise RuntimeError('synthetic helper')
    mp.setattr(m.server,'_complete_generic_gateway_payment',complete)
    m.representation=representation


def invoke(m,invoice=None):
    value=invoice if invoice is not None else as_row(dict(m.db.get_custom_gateway_invoice(m.iid)),m.representation)
    return asyncio.run(m.server._complete_custom_gateway_payment(m.db,m.tenant,value))


def status(m):return m.db.get_custom_gateway_invoice(m.iid)['status']


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('initial',['new','pending','expired','rejected','completed'])
def test_custom_completion_lifecycle(mini,monkeypatch,representation,kind,initial):
    m=mini;prepare(m,monkeypatch,representation,kind,initial=initial);before=dump(m.db)
    assert invoke(m) is None
    if initial=='completed':assert m.trace==[] and not m.calls and dump(m.db)==before
    else:
        assert m.trace==[('status',m.iid,'completed'),('helper',m.iid)]
        assert len(m.calls)==1 and (m.calls[0]['user_id'],m.calls[0]['ref_id'],m.calls[0]['amount_toman'],m.calls[0]['status'])==(5101,m.oid,900,initial)
    assert status(m)=='completed' and m.db.get_custom_gateway_invoice(m.sibling)['status']=='new'
    assert m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    before=dump(m.db);m.trace.clear();m.calls.clear()
    assert invoke(m) is None and not m.trace and not m.calls and dump(m.db)==before


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('initial',['new','pending','completed'])
def test_custom_composite_before_status(mini,monkeypatch,representation,marker,initial):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,initial);before=dump(m.db)
    error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 custom completion before status/helper'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit custom completion refusal'


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('initial',['new','pending'])
@pytest.mark.parametrize('fault',['status','helper'])
def test_custom_fault_retry(mini,monkeypatch,representation,initial,fault):
    m=mini;prepare(m,monkeypatch,representation,initial=initial,fault=fault)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    assert m.trace==[('status',m.iid,'completed')]+([('helper',m.iid)] if fault=='helper' else [])
    assert status(m)==('completed' if fault=='helper' else initial)
    assert len(m.calls)==int(fault=='helper')
    m.fault=None;m.trace.clear();m.calls.clear()
    assert invoke(m) is None
    assert m.trace==([] if fault=='helper' else [('status',m.iid,'completed'),('helper',m.iid)])
    assert len(m.calls)==int(fault=='status') and status(m)=='completed'


@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_custom_stale_invoice_repeats_helper(mini,monkeypatch,representation):
    m=mini;prepare(m,monkeypatch,representation)
    invoice=as_row(dict(m.db.get_custom_gateway_invoice(m.iid)),representation)
    assert invoke(m,invoice) is None and invoke(m,invoice) is None
    assert m.trace==[('status',m.iid,'completed'),('helper',m.iid)]*2 and len(m.calls)==2
    assert all(c['status']=='new' for c in m.calls)


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('invoice_kind',['wallet_topup','unknown'])
def test_custom_unrelated_composite_not_blanket_ban(mini,monkeypatch,representation,invoice_kind):
    m=mini;prepare(m,monkeypatch,representation,'composite','order',invoice_kind=invoice_kind)
    assert invoke(m) is None
    assert m.trace==[('status',m.iid,'completed'),('helper',m.iid)] and m.calls[0]['kind']==invoice_kind
