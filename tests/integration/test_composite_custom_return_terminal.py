"""T050gh/gi: verify-enabled terminal return outcomes, admission and retry."""
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini
from tests.integration.test_composite_custom_return_upstream import prepare,invoke,text,status,logs
from tests.integration.test_composite_ai_catalog_legacy import dump

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('initial',['completed','expired','rejected','failed'])
@pytest.mark.parametrize('outcome',['paid','failed','low','missing','fallback','engine_error'])
def test_terminal_return_outcomes(mini,monkeypatch,representation,kind,initial,outcome):
    m=mini;prepare(m,monkeypatch,representation,kind,initial=initial,outcome=outcome)
    good=outcome in ['paid','missing','fallback'];deliver=good and initial!='completed'
    response=invoke(m)
    assert response.status_code==200 and ('پرداخت شما تایید شد' in text(response))==good
    assert status(m)==('completed' if good else 'failed')
    assert m.trace==['compute','remote']+(['status','helper'] if deliver else [] if good else ['status'])
    assert len(m.calls)==int(deliver) and not logs(m)
    if deliver:assert (m.calls[0]['status'],m.calls[0]['amount_toman'],m.calls[0]['user_id'],m.calls[0]['ref_id'])==(initial,900,5101,m.oid)
    if outcome=='engine_error':assert 'synthetic engine' in text(response)
    else:
        assert m.requests==[('POST','https://synthetic.invalid/main/verify',{},'json',{'amount':'900' if outcome=='fallback' else '18000','toman':'900','ref':'synthetic-ref','txn':'synthetic-txn','query':'synthetic-code'})]
    if outcome=='low':assert 'هم‌خوانی ندارد' in text(response)
    assert m.db.get_custom_gateway_invoice(m.sibling)['status']=='new' and m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    m.trace.clear();m.calls.clear();invoke(m)
    assert m.trace==['compute','remote']+([] if good else ['status']) and not m.calls

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('initial',['completed','expired','rejected','failed'])
@pytest.mark.parametrize('outcome',['paid','failed','low'])
def test_terminal_return_admission(mini,monkeypatch,representation,marker,initial,outcome):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,initial=initial,outcome=outcome);before=dump(m.db);error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 terminal return before compute/remote/status/wrapper'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit terminal return refusal'

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('initial,fault,outcome',[(s,f,'paid') for s in ['completed','expired','rejected','failed'] for f in ['compute','remote']]+[(s,f,'paid') for s in ['expired','rejected','failed'] for f in ['status','helper']]+[('completed','status',o) for o in ['failed','low','engine_error']])
def test_terminal_return_fault_retry(mini,monkeypatch,representation,initial,fault,outcome):
    m=mini;prepare(m,monkeypatch,representation,initial=initial,fault=fault,outcome=outcome)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    seq=['compute','remote','status','helper'];assert m.trace==seq[:seq.index(fault)+1]
    assert status(m)==('completed' if fault=='helper' else initial) and not logs(m)
    m.fault=None;m.trace.clear();m.calls.clear();r=invoke(m)
    good=outcome=='paid';deliver=good and initial!='completed' and fault!='helper'
    assert r.status_code==200 and status(m)==('completed' if good else 'failed')
    assert m.trace==['compute','remote']+(['status','helper'] if deliver else [] if good else ['status']) and len(m.calls)==int(deliver)
