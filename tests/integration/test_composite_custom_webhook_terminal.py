"""T050gf/gg: previously unbounded terminal webhook status and failure paths."""
import json
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini
from tests.integration.test_composite_custom_webhook_upstream import prepare,invoke,status,logs
from tests.integration.test_composite_ai_catalog_legacy import dump


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('initial',['completed','expired','rejected'])
@pytest.mark.parametrize('outcome',['paid','failed','unmapped'])
def test_terminal_webhook_lifecycle(mini,monkeypatch,representation,kind,initial,outcome):
    m=mini;prepare(m,monkeypatch,representation,kind,outcome=outcome,initial=initial)
    assert invoke(m)=={'status':'ok'}
    good=outcome=='paid';deliver=good and initial!='completed'
    expected='completed' if good else 'failed' if outcome=='failed' else 'pending'
    assert status(m)==expected
    assert m.trace==(['log','status','helper'] if deliver else ['log'] if good else ['log','status'])
    assert len(m.calls)==int(deliver)
    if deliver:assert (m.calls[0]['status'],m.calls[0]['ref_id'],m.calls[0]['amount_toman'],m.calls[0]['user_id'])==(initial,m.oid,900,5101)
    ls=logs(m);assert len(ls)==1 and ls[0]['status']==('True' if good else 'False' if outcome=='failed' else 'None')
    assert ls[0]['gateway']=='custom:synthetic' and ls[0]['txn_id']=='synthetic-txn' and ls[0]['verified']==1 and json.loads(ls[0]['raw_body'])==m.body
    assert m.db.get_custom_gateway_invoice(m.sibling)['status']=='new' and m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    m.trace.clear();m.calls.clear();assert invoke(m)=={'status':'ok'}
    assert status(m)==expected and m.trace==(['log'] if good else ['log','status']) and not m.calls and len(logs(m))==2


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('outcome',['paid','failed','unmapped'])
def test_completed_composite_before_log(mini,monkeypatch,representation,marker,outcome):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,outcome=outcome,initial='completed');before=dump(m.db);error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 completed custom webhook before log/status/wrapper'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit completed webhook refusal'


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('initial',['expired','rejected'])
@pytest.mark.parametrize('fault',['log','status','helper'])
def test_terminal_paid_fault_retry(mini,monkeypatch,representation,initial,fault):
    m=mini;prepare(m,monkeypatch,representation,fault=fault,initial=initial)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    sequence=['log','status','helper'];assert m.trace==sequence[:sequence.index(fault)+1]
    assert status(m)==('completed' if fault=='helper' else initial) and len(logs(m))==int(fault!='log')
    m.fault=None;m.trace.clear();m.calls.clear()
    assert invoke(m)=={'status':'ok'} and status(m)=='completed'
    assert m.trace==(['log'] if fault=='helper' else sequence) and len(m.calls)==int(fault!='helper')
    assert len(logs(m))==1+int(fault!='log')


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('outcome',['failed','unmapped'])
@pytest.mark.parametrize('fault',['log','status'])
def test_completed_negative_fault_retry(mini,monkeypatch,representation,outcome,fault):
    m=mini;prepare(m,monkeypatch,representation,outcome=outcome,fault=fault,initial='completed')
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    assert status(m)=='completed' and m.trace==(['log'] if fault=='log' else ['log','status']) and not m.calls
    assert len(logs(m))==int(fault=='status')
    m.fault=None;m.trace.clear()
    assert invoke(m)=={'status':'ok'} and status(m)==('failed' if outcome=='failed' else 'pending')
    assert m.trace==['log','status'] and not m.calls and len(logs(m))==1+int(fault=='status')
