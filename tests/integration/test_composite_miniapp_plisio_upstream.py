"""T050gr/gs: actual Plisio upstream HMAC/parser/SQL status, independent of stock effects.

Supplied resolved main tenant and synthetic independently signed payloads. No HTTP
routing/remote provider claim; approved order isolates upstream completed branch.
"""
import asyncio
import hashlib
import hmac
import json
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_plisio_inline_stock import prepare as stock_prepare, logs, business
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini
from tests.integration.test_composite_ai_catalog_legacy import dump

KEY='synthetic-upstream-key'


def sign(body):
    body=dict(body)
    body['verify_hash']=hmac.new(KEY.encode(),json.dumps(body,separators=(',',':'),ensure_ascii=False).encode(),hashlib.sha1).hexdigest()
    return body


def prepare(m,mp,representation='dict',kind=None,marker='product',initial='new',incoming='pending'):
    stock_prepare(m,mp,representation,kind,marker)
    m.db.set_setting('plisio_api_key',KEY)
    with m.db._get_conn() as c:
        c.execute("UPDATE orders SET status='approved' WHERE id=?",(m.oid,))
        c.execute('UPDATE crypto_invoices SET status=?,currency=? WHERE id=?',(initial,'BTC',m.iid))
    m.body=sign({'txn_id':'synthetic-inline','status':incoming,'currency':'USDT_TRX','order_name':'خرید مصنوعی'})
    m.parser='json';m.reads=[];m.initial=initial
    old=m.db.get_crypto_invoice_by_txn
    def lookup(*a):
        m.reads.append('lookup')
        if m.fault=='lookup' and 'log_webhook_event' in m.events:raise RuntimeError('synthetic upstream fault')
        return old(*a)
    mp.setattr(m.db,'get_crypto_invoice_by_txn',lookup)
    m.events.clear();m.trace.clear()


def invoke(m):
    async def body():
        if m.parser in {'form','broken_form'}:raise ValueError('synthetic JSON parse')
        if m.parser=='broken_json':raise RuntimeError('synthetic JSON parse')
        return m.body
    async def form():
        if m.parser=='broken_form':raise RuntimeError('synthetic form parse')
        return list(m.body.items())
    m.error=None
    try:return asyncio.run(m.server.api_plisio_webhook(SimpleNamespace(json=body,form=form),m.tenant))
    except Exception as e:m.error=e;return None


def assert_log(m,verified,error=None):
    row=logs(m)[-1]
    assert (row['gateway'],row['txn_id'],row['status'],row['verified'])==('plisio',m.body.get('txn_id'),m.body.get('status'),int(verified))
    assert json.loads(row['raw_body'])==m.body
    assert row['error']==error


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('initial',['new','completed'])
@pytest.mark.parametrize('incoming',['pending','expired','completed'])
def test_composite_upstream_status_before_log(mini,monkeypatch,representation,marker,initial,incoming):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,initial,incoming);before=dump(m.db)
    for _ in range(2):
        invoke(m)
        assert not m.events and dump(m.db)==before,'missing T053 Plisio upstream status admission'
        assert isinstance(m.error,HTTPException) and m.error.status_code==403 and 'composite' in m.error.detail.lower(),'missing T053 explicit upstream refusal'
        assert not m.messages and not m.delivery and not m.photos


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('initial',['new','pending','failed','completed'])
@pytest.mark.parametrize('incoming',['new','pending','pending internal','expired','error','completed'])
def test_legacy_upstream_status_currency_repeat(mini,monkeypatch,representation,kind,initial,incoming):
    m=mini;prepare(m,monkeypatch,representation,kind,initial=initial,incoming=incoming);state=business(m)
    expected=initial if initial=='completed' else 'pending' if incoming in {'new','pending','pending internal'} else incoming
    for attempt in range(2):
        m.events.clear()
        terminal=initial=='completed' or attempt==1 and expected=='completed'
        assert invoke(m)=={'status':'already_completed' if terminal else 'ok'} and m.error is None
        assert m.events==['log_webhook_event',*([] if terminal else ['update_crypto_invoice_status'])]
        row=m.get_invoice(m.iid)
        assert (row['status'],row['currency'])==(expected,'BTC' if initial=='completed' else 'USDT_TRX')
        assert business(m)==state and not m.messages and not m.delivery and not m.photos
        assert len(logs(m))==attempt+1
        assert_log(m,True)
        assert m.get_invoice(m.sibling)['status']=='new'


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('mode',['bad_hash','missing_hash','tampered','changed_key','missing_txn','missing_status','unknown_txn','form','empty_key'])
def test_auth_parser_and_lookup_controls(mini,monkeypatch,representation,mode):
    m=mini;prepare(m,monkeypatch,representation)
    if mode=='bad_hash':m.body['verify_hash']='0'*40
    if mode=='missing_hash':del m.body['verify_hash']
    if mode=='tampered':m.body['order_name']+='!'
    if mode=='changed_key':m.db.set_setting('plisio_api_key','synthetic-other-key')
    if mode=='empty_key':
        m.db.set_setting('plisio_api_key','');monkeypatch.setattr(m.server.crypto_payment,'PLISIO_API_KEY','')
    if mode in {'missing_txn','missing_status','unknown_txn'}:
        b={k:v for k,v in m.body.items() if k!='verify_hash'}
        if mode=='unknown_txn':b['txn_id']='unknown-synthetic'
        else:b.pop('txn_id' if mode=='missing_txn' else 'status')
        m.body=sign(b)
    if mode=='form':m.parser='form'
    state=business(m);invoice=dict(m.get_invoice(m.iid));result=invoke(m)
    invalid=mode in {'bad_hash','missing_hash','tampered','changed_key','empty_key'}
    incomplete=mode in {'missing_txn','missing_status'}
    if invalid or incomplete:
        assert result is None and isinstance(m.error,HTTPException) and m.error.status_code==(401 if invalid else 400)
        assert m.events==['log_webhook_event'] and not m.reads
        assert dict(m.get_invoice(m.iid))==invoice
        assert_log(m,not invalid,'امضای کال‌بک نامعتبر است (verify_hash mismatch).' if invalid else 'داده‌ی کال‌بک ناقص است (txn_id/status خالی).')
    else:
        assert result=={'status':'ignored' if mode=='unknown_txn' else 'ok'} and m.error is None
        assert m.events==['log_webhook_event',*(['update_crypto_invoice_status'] if mode=='form' else [])]
        assert m.reads and m.get_invoice(m.iid)['status']==('pending' if mode=='form' else 'new')
        assert_log(m,True)
    assert business(m)==state and not m.messages and not m.delivery and not m.photos


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('fault',['log_webhook_event','lookup','update_crypto_invoice_status','broken_form'])
@pytest.mark.parametrize('incoming',['pending','completed'])
def test_upstream_fault_persistence_fresh_retry(mini,monkeypatch,representation,fault,incoming):
    m=mini;prepare(m,monkeypatch,representation,incoming=incoming);m.fault=fault
    if fault=='broken_form':m.parser='broken_form'
    state=business(m);before=dict(m.get_invoice(m.iid))
    assert invoke(m) is None and type(m.error) is RuntimeError
    assert str(m.error)==('synthetic upstream fault' if fault=='lookup' else 'synthetic form parse' if fault=='broken_form' else 'synthetic inline fault')
    assert m.events==([] if fault=='broken_form' else ['log_webhook_event',*(['update_crypto_invoice_status'] if fault=='update_crypto_invoice_status' else [])])
    assert dict(m.get_invoice(m.iid))==before and business(m)==state
    assert len(logs(m))==int(fault in {'lookup','update_crypto_invoice_status'})
    m.fault=None;m.parser='json';m.events.clear();m.reads.clear()
    assert invoke(m)=={'status':'ok'} and m.error is None
    assert m.events==['log_webhook_event','update_crypto_invoice_status'] and m.reads
    assert (m.get_invoice(m.iid)['status'],m.get_invoice(m.iid)['currency'])==(incoming,'USDT_TRX')
    assert len(logs(m))==1+int(fault in {'lookup','update_crypto_invoice_status'})
    assert_log(m,True)
    assert business(m)==state and not m.messages and not m.delivery and not m.photos
