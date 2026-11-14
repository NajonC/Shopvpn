"""T050fz/ga: actual SMS entrypoint, matcher and SQL; downstream fulfillment spy."""
import asyncio,json
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini,_shop
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row


def prepare(m,mp,representation='dict',kind=None,marker='product',fault=None,invoice_kind='order'):
    m.db=m.main;db=m.db;m.trace=[];m.calls=[];m.fault=fault
    db.add_or_update_user(5101,'buyer','Buyer');m.pid=_shop(db,'SMS',1000,['vless://synthetic'])
    m.oid=db.create_order(5101,m.pid,900)
    card=db.create_card_to_card_card('synthetic-card','Synthetic','Synthetic')
    m.iid=db.create_card_to_card_invoice(card,invoice_kind,m.oid,5101,900,1023,'2099-01-01T00:00:00')
    m.sibling=db.create_card_to_card_invoice(card,'order',m.oid,5101,900,1044,'2099-01-01T00:00:00')
    db.set_setting('card_to_card_sms_webhook_token','synthetic-token')
    db.set_setting('card_to_card_sms_amount_unit','rial')
    for name,target in [('get_order',m.oid),('get_product',m.pid)]:
        old=getattr(db,name)
        def get(value,_old=old,_name=name,_target=target):
            row=_old(value)
            if row is None:return None
            data=dict(row)
            if kind is not None and value==_target and marker==('order' if _name=='get_order' else 'product'):data['service_kind']=kind
            return as_row(data,representation)
        mp.setattr(db,name,get)
    for name,label in [('expire_stale_card_to_card_invoices','expire'),('complete_card_to_card_invoice','complete'),('log_webhook_event','log')]:
        old=getattr(db,name)
        def call(*a,_old=old,_label=label,**kw):
            m.trace.append(_label)
            if m.fault==_label:raise RuntimeError('synthetic '+_label)
            return _old(*a,**kw)
        mp.setattr(db,name,call)
    m.tenant=SimpleNamespace(db=db,tenant_id='',bot_token='synthetic')
    async def helper(db,tenant,invoice):
        m.trace.append('helper');assert db is m.db and tenant is m.tenant
        m.calls.append(dict(invoice))
        if m.fault=='helper':raise RuntimeError('synthetic helper')
    mp.setattr(m.server,'_complete_generic_gateway_payment',helper)
    m.body={'matched_amount':'۱۰٬۲۳۰','sender':'synthetic-bank','body':'synthetic SMS','device_id':'synthetic-device'}


def invoke(m,token='synthetic-token',raw=None):
    async def body():return json.dumps(m.body,ensure_ascii=False).encode() if raw is None else raw
    return asyncio.run(m.server.api_sms_forwarder_webhook(SimpleNamespace(body=body),m.tenant,token))
def status(m):return m.db.get_card_to_card_invoice(m.iid)['status']
def logs(m):
    with m.db._get_conn() as c:return [dict(r) for r in c.execute('SELECT * FROM payment_webhook_logs ORDER BY id')]


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('unit,amount',[('rial','۱۰٬۲۳۰'),('toman','١٠٢٣')])
def test_sms_success_repeat(mini,monkeypatch,representation,kind,unit,amount):
    m=mini;prepare(m,monkeypatch,representation,kind);m.db.set_setting('card_to_card_sms_amount_unit',unit);m.body['matched_amount']=amount
    assert invoke(m)=={'status':'ok'} and m.trace==['expire','complete','log','helper']
    row=m.db.get_card_to_card_invoice(m.iid)
    assert (row['status'],row['matched_sender'],row['matched_body'],row['matched_device_id'])==('completed','synthetic-bank','synthetic SMS','synthetic-device')
    assert len(m.calls)==1 and (m.calls[0]['ref_id'],m.calls[0]['user_id'],m.calls[0]['amount_toman'],m.calls[0]['status'])==(m.oid,5101,1023,'completed')
    assert m.db.get_card_to_card_invoice(m.sibling)['status']=='pending' and m.db.get_order(m.oid)['status']=='pending' and m.db.count_available_configs(m.pid)==1
    log=logs(m)[-1];assert log['gateway']=='card_to_card_sms' and log['txn_id']==str(m.iid) and log['status']=='matched' and log['verified']==1 and json.loads(log['raw_body'])==m.body
    m.trace.clear();m.calls.clear();assert invoke(m)=={'status':'ignored'} and m.trace==['expire','log'] and not m.calls and logs(m)[-1]['status']=='no_match'


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
def test_sms_composite_before_matching(mini,monkeypatch,representation,marker):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker);before=dump(m.db);error=None
    try:invoke(m)
    except HTTPException as e:error=e
    assert not m.trace and not m.calls and dump(m.db)==before,'missing T053 SMS refusal before match/status/log'
    assert error is not None and error.status_code==403 and 'composite' in error.detail.lower(),'missing T053 explicit SMS refusal'


@pytest.mark.parametrize('control',['bad_token','empty_token','missing_secret','no_amount','malformed','no_match'])
def test_sms_controls(mini,monkeypatch,control):
    m=mini;prepare(m,monkeypatch);token='synthetic-token';raw=None
    if control=='missing_secret':m.db.set_setting('card_to_card_sms_webhook_token','')
    if control=='bad_token':token='wrong'
    if control=='empty_token':token=''
    if control=='no_amount':m.body['matched_amount']='no digits'
    if control=='malformed':raw=b'{'
    if control=='no_match':m.body['matched_amount']='99990'
    if control in ['bad_token','empty_token','missing_secret']:
        with pytest.raises(HTTPException) as e:invoke(m,token,raw)
        assert e.value.status_code==401 and m.trace==['log'] and logs(m)[-1]['verified']==0
    else:
        assert invoke(m,token,raw)=={'status':'ignored'}
        assert m.trace==(['expire','log'] if control=='no_match' else ['log'])
        assert logs(m)[-1]['status']==('no_match' if control=='no_match' else 'no_amount')
    assert status(m)=='pending' and not m.calls


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('fault',['expire','complete','log','helper'])
def test_sms_fault_retry(mini,monkeypatch,representation,fault):
    m=mini;prepare(m,monkeypatch,representation,fault=fault)
    with pytest.raises(RuntimeError,match='synthetic '+fault):invoke(m)
    sequence=['expire','complete','log','helper'];assert m.trace==sequence[:sequence.index(fault)+1]
    assert status(m)==('completed' if fault in ['log','helper'] else 'pending')
    m.fault=None;m.trace.clear();m.calls.clear()
    assert invoke(m)=={'status':'ignored' if fault in ['log','helper'] else 'ok'}
    assert m.trace==(['expire','log'] if fault in ['log','helper'] else sequence)
    assert len(m.calls)==int(fault in ['expire','complete']) and status(m)=='completed'


@pytest.mark.parametrize('invoice_kind',['wallet_topup','unknown'])
def test_sms_unrelated_composite_kind(mini,monkeypatch,invoice_kind):
    m=mini;prepare(m,monkeypatch,kind='composite',marker='order',invoice_kind=invoice_kind)
    assert invoke(m)=={'status':'ok'} and m.calls[0]['kind']==invoice_kind
