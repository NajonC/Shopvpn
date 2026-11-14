"""T050gj/gk: failed webhook recovery and terminal low/missing amounts."""
import json
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini
from tests.integration.test_composite_custom_webhook_upstream import prepare,invoke,status,logs
from tests.integration.test_composite_ai_catalog_legacy import dump


def setup(m,mp,representation,kind=None,marker='product',initial='failed',outcome='paid',fault=None):
    prepare(m,mp,representation,kind,marker,initial=initial,outcome=outcome,fault=fault)
    if outcome=='missing':del m.body['amount']
    if fault=='log2':
        old=m.db.log_webhook_event;count=0
        def log(*a,**kw):
            nonlocal count
            count+=1
            if count==2 and m.fault=='log2':m.trace.append('log');raise RuntimeError('synthetic log2')
            return old(*a,**kw)
        mp.setattr(m.db,'log_webhook_event',log)

CASES=[('failed',o) for o in ['paid','failed','unmapped']]+[(s,o) for s in ['completed','expired','rejected','failed'] for o in ['low','missing']]
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('initial,outcome',CASES)
def test_webhook_failed_and_terminal_amount(mini,monkeypatch,representation,kind,initial,outcome):
    m=mini;setup(m,monkeypatch,representation,kind,initial=initial,outcome=outcome)
    good=outcome in ['paid','missing'];deliver=good and initial!='completed'
    sequence=['log','status','helper'] if deliver else ['log'] if good else ['log','log','status'] if outcome=='low' else ['log','status']
    expected='completed' if good else 'pending' if outcome=='unmapped' else 'failed'
    assert invoke(m)=={'status':'ok'} and status(m)==expected and m.trace==sequence and len(m.calls)==int(deliver)
    if deliver:assert (m.calls[0]['status'],m.calls[0]['amount_toman'],m.calls[0]['user_id'],m.calls[0]['ref_id'])==(initial,900,5101,m.oid)
    ls=logs(m);assert [l['status'] for l in ls]==(['True','amount_mismatch'] if outcome=='low' else ['True' if good else 'None' if outcome=='unmapped' else 'False'])
    assert all(l['gateway']=='custom:synthetic' and l['txn_id']=='synthetic-txn' and l['verified']==1 and json.loads(l['raw_body'])==m.body for l in ls)
    if outcome=='low':assert '(890)' in ls[1]['error'] and '(900)' in ls[1]['error']
    assert m.db.get_custom_gateway_invoice(m.sibling)['status']=='new' and m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    m.trace.clear();m.calls.clear();assert invoke(m)=={'status':'ok'} and status(m)==expected
    assert m.trace==(['log'] if good else sequence) and not m.calls and len(logs(m))==2*len(ls)

ADMISSION=[(s,o) for s in ['failed','expired','rejected'] for o in ['paid','failed','unmapped']]+[(s,o) for s in ['completed','expired','rejected','failed'] for o in ['low','missing']]
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('initial,outcome',ADMISSION)
def test_webhook_terminal_amount_admission(mini,monkeypatch,representation,marker,initial,outcome):
    m=mini;setup(m,monkeypatch,representation,'composite',marker,initial,outcome);before=dump(m.db);error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 terminal amount webhook before log/status/wrapper'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit terminal amount webhook refusal'

FAULTS=[('failed','paid',f) for f in ['log','status','helper']]+[('failed',o,f) for o in ['failed','unmapped'] for f in ['log','status']]+[(s,'low',f) for s in ['completed','expired','rejected','failed'] for f in ['log','log2','status']]+[(s,'missing',f) for s in ['completed','expired','rejected','failed'] for f in (['log'] if s=='completed' else ['log','status','helper'])]
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('initial,outcome,fault',FAULTS)
def test_webhook_terminal_amount_fault_retry(mini,monkeypatch,representation,initial,outcome,fault):
    m=mini;setup(m,monkeypatch,representation,initial=initial,outcome=outcome,fault=fault)
    seq=['log','log','status'] if outcome=='low' else ['log','status','helper']
    index=1 if fault=='log2' else seq.index(fault)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    assert m.trace==seq[:index+1] and status(m)==('completed' if fault=='helper' else initial)
    count=0 if fault=='log' else 2 if outcome=='low' and fault=='status' else 1
    assert len(logs(m))==count
    m.fault=None;m.trace.clear();m.calls.clear();assert invoke(m)=={'status':'ok'}
    good=outcome in ['paid','missing'];deliver=good and initial!='completed' and fault!='helper'
    expected='completed' if good else 'pending' if outcome=='unmapped' else 'failed'
    assert status(m)==expected and m.trace==(['log','status','helper'] if deliver else ['log'] if good else ['log','log','status'] if outcome=='low' else ['log','status'])
    assert len(m.calls)==int(deliver) and len(logs(m))==count+(2 if outcome=='low' else 1)
