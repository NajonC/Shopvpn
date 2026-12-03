"""R45: selected live fixed request before pending reuse, remote create or True."""
import asyncio,json
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import extra_gateway_payment as egp
from tests.integration.test_composite_selected_extra_request_sql import request_sql,seed,rows,add,BUYER,OWNER
from tests.integration.test_composite_ai_catalog_legacy import dump
MODES=('protected','legacy','unrelated_order','wallet_collision','unrelated_request','nonfixed')
CASES=[(entry,mode) for entry in ('create_new','create_reuse','payable') for mode in MODES]
TENANT='selected-tenant';REMOTE='selected-remote';URL='https://pay.example.invalid/selected';META={'retained':'selected','quantity':3}

def non_invoice(state):
    return [x for x in state if not x.startswith('INSERT INTO "extra_gateway_invoices"') and not x.startswith('INSERT INTO "sqlite_sequence" VALUES(\'extra_gateway_invoices\'')]

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_extra_payable(request_sql,monkeypatch,caplog,entry,mode):
    c=request_sql;db=c.db;seed(c,mode);db.add_or_update_user(BUYER+1,'other','Other')
    if mode=='nonfixed':
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.selected,))
            conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(c.rid,))
    kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request';key='zarinpal';events=[]
    monkeypatch.setattr(egp,'API_BASE_URL','https://shop.example.invalid')
    db.set_setting(egp.registry.enable_setting(key),'1');db.set_setting('zarinpal_merchant_id','synthetic-key')
    assert egp.is_available(db,key)
    # Each decoy differs in exactly one component of (gateway,kind,ref_id).
    add(c,kind,c.rid,'pending','aqayepardakht')
    add(c,'wallet_topup' if kind=='reseller_request' else 'reseller_request',c.rid)
    add(c,kind,c.allowed)
    cached=add(c,kind,c.rid) if entry in {'create_reuse','payable'} else None
    before=rows(c);snapshot=dump(db);order=dict(db.get_order(c.rid));request=dict(db.get_reseller_request(c.rid))
    pending=db.get_pending_extra_invoice_for_ref
    def lookup(*a):events.append(('lookup',a,rows(c)));return pending(*a)
    monkeypatch.setattr(db,'get_pending_extra_invoice_for_ref',lookup)
    persist=db.create_extra_invoice
    def create(*a,**kw):events.append(('persist',a,kw,rows(c)));return persist(*a,**kw)
    monkeypatch.setattr(db,'create_extra_invoice',create)
    original_result=egp._result
    def publication(row):events.append(('result',dict(row),rows(c)));return original_result(row)
    monkeypatch.setattr(egp,'_result',publication)
    async def remote(*a):events.append(('remote',a,rows(c)));return {'remote_id':REMOTE,'payment_url':URL,'meta':META.copy()}
    monkeypatch.setattr(egp.clients,'zarinpal_create',remote)
    tokens=iter(['1234abcd','1234abce','1234abcf']);monkeypatch.setattr(egp.secrets,'token_hex',lambda n:next(tokens))
    def invoke():return asyncio.run(egp.create_invoice_for(db,TENANT,BUYER,key,kind,c.rid,900,'Selected fixed request'))
    if entry=='payable':
        result=asyncio.run(egp.ref_still_payable(db,db.get_extra_invoice(cached)))
        assert result is (mode!='protected'),'selected fixed-request payable admission before True'
        assert dump(db)==snapshot and events==[],'selected payable predicate has no claim/refund/invoice/publication effects'
        assert dict(db.get_order(c.rid))==order and dict(db.get_reseller_request(c.rid))==request
        return
    reason=None;result=None
    try:result=invoke()
    except egp.ExtraGatewayError as exc:reason=str(exc)
    if mode=='protected':
        assert events==[] and dump(db)==snapshot,'selected fixed-request invoice crossed lookup/remote/persistence/publication boundary'
        assert reason is not None and 'composite' in reason.lower(),'explicit selected fixed-request invoice refusal'
        assert URL not in reason+caplog.text and 'synthetic-key' not in reason+caplog.text
        return
    assert reason is None and isinstance(result,dict),'permitted selected fixed-request invoice remains admitted'
    assert events[0]==('lookup',(key,kind,c.rid),before),'exact gateway kind reference lookup before creation or publication'
    after=rows(c)
    if entry=='create_reuse':
        selected=before[cached]
        assert events==[('lookup',(key,kind,c.rid),before),('result',selected,before)],'exact selected pending invoice reused without remote or persistence'
        assert dump(db)==snapshot,'pending reuse preserves all stored rows and sequences'
        assert result=={'invoice_id':cached,'payment_url':selected['payment_url'],'meta':json.loads(selected['meta']),'payable_amount':901,'gateway':key},'exact selected pending reuse result'
    else:
        number=('w' if kind=='wallet_topup' else 'r')+str(c.rid)+'x1234abcd'
        callback='https://shop.example.invalid/api/pay-return/zarinpal?b='+TENANT
        assert [e[0] for e in events]==['lookup','remote','persist','result'],'new creation exact lookup remote persistence publication ordering'
        assert events[1]==('remote',('synthetic-key',900,callback,'Selected fixed request',number),before),'exact selected tenant gateway amount description order-number provider call'
        assert events[2]==('persist',(key,kind,c.rid,BUYER,900,900,REMOTE,number,URL,META),{},before),'exact selected invoice persistence arguments after remote success'
        iid=result['invoice_id'];assert iid not in before and after.keys()==before.keys()|{iid},'one selected new invoice persisted'
        row=after[iid]
        assert {k:row[k] for k in ['gateway','kind','ref_id','user_id','amount_toman','payable_amount','remote_id','order_number','payment_url','status']}==dict(gateway=key,kind=kind,ref_id=c.rid,user_id=BUYER,amount_toman=900,payable_amount=900,remote_id=REMOTE,order_number=number,payment_url=URL,status='new'),'exact persisted selected invoice identity values and URL'
        assert json.loads(row['meta'])==META and events[3]==('result',row,after),'publication observes exact persisted selected metadata and row'
        assert result==dict(invoice_id=iid,payment_url=URL,meta=META,payable_amount=900,gateway=key),'exact new selected public invoice result'
        assert all(after[i]==row for i,row in before.items()),'all different gateway kind reference invoice decoys retained'
        assert non_invoice(dump(db))==non_invoice(snapshot),'new invoice does not modify request order wallet or other sequences'
    saved=dump(db);events.clear();assert invoke()==result,'repeat returns same exact selected pending invoice'
    assert [e[0] for e in events]==['lookup','result'] and events[0][1]==(key,kind,c.rid) and dump(db)==saved,'pending reuse never creates duplicate remote or local invoice'
    assert dict(db.get_order(c.rid))==order and dict(db.get_reseller_request(c.rid))==request,'typed request and colliding ordinary order retained'
