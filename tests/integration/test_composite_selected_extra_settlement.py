"""R46/R47: caller-local fixed-request admission, real claim/metadata and handoff."""
import asyncio,json
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import extra_gateway_payment as egp
from tests.integration.test_composite_selected_extra_request_sql import request_sql,seed,rows,add,BUYER,Clock
from tests.integration.test_composite_selected_extra_payable import non_invoice
from tests.integration.test_composite_ai_catalog_legacy import dump
MODES=('protected','legacy','unrelated_order','wallet_collision','unrelated_request','nonfixed')
CASES=[(entry,mode) for entry in ('check_paid','process','stars') for mode in MODES]+[('check_cached',mode) for mode in ('protected','legacy')]
TEXT='selected synthetic delivery';CHARGE='selected-charge-batch90';META={'retained':'selected','charge_id':'old-charge','quantity':3}

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_extra_settlement(request_sql,monkeypatch,caplog,entry,mode):
    c=request_sql;db=c.db;seed(c,mode)
    if mode=='nonfixed':
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.selected,))
            conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(c.rid,))
    kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request';key='tgstars' if entry=='stars' else 'zarinpal'
    sibling=add(c,'wallet_topup',c.rid,'pending',key)
    iid=add(c,kind,c.rid,'completed' if entry=='check_cached' else 'pending',key)
    with db._get_conn() as conn:conn.execute('UPDATE extra_gateway_invoices SET meta=? WHERE id=?',(json.dumps(META),iid))
    invoice=db.get_extra_invoice(iid);before=rows(c);snapshot=dump(db);events=[]
    db.set_setting('zarinpal_merchant_id','synthetic-key');snapshot=dump(db)
    for name,label in [('claim_extra_invoice','claim'),('merge_extra_invoice_meta','merge'),('release_extra_invoice','release'),('update_extra_invoice_status','status'),('get_extra_invoice','read')]:
        original=getattr(db,name)
        def observe(*a,_label=label,_original=original,**kw):events.append((_label,a,kw,rows(c)));return _original(*a,**kw)
        monkeypatch.setattr(db,name,observe)
    class Bot:
        async def send_message(self,uid,text,**kw):events.append(('send',uid,text,kw,rows(c)))
    bot=Bot()
    async def notifier(*a):events.append(('notifier',a,rows(c)))
    async def delivery(dbarg,botarg,row,notify=None):
        events.append(('deliver',dbarg is db,botarg is bot,dict(row),notify is notifier,rows(c)));return TEXT
    monkeypatch.setattr(egp,'deliver',delivery)
    if entry=='process':
        # Explicitly permissive callee: a correct check guard cannot mask caller admission.
        async def permissive_check(dbarg,row):
            events.append(('check',dbarg is db,dict(row),rows(c)))
            dbarg.claim_extra_invoice(row['id']);return 'verified_now'
        monkeypatch.setattr(egp,'check_invoice',permissive_check)
    else:
        remote=egp._remote_state
        async def observed_remote(dbarg,row):events.append(('remote',dbarg is db,dict(row),rows(c)));return await remote(dbarg,row)
        monkeypatch.setattr(egp,'_remote_state',observed_remote)
        async def verify(*a):events.append(('verify',a,rows(c)));return egp.clients.PAID
        monkeypatch.setattr(egp.clients,'zarinpal_verify',verify)
    async def invoke():
        if entry.startswith('check'):return await egp.check_invoice(db,invoice)
        if entry=='process':return await egp.process_invoice(db,bot,invoice,notifier)
        return await egp.process_stars_payment(db,bot,iid,BUYER,901,'XTR',CHARGE,notifier)
    result=asyncio.run(invoke());text=result[0] if entry=='process' else result
    if mode=='protected':
        assert [e for e in events if e[0]!='read']==[] and dump(db)==snapshot,'selected fixed-request settlement crossed remote claim metadata handoff boundary'
        assert isinstance(text,str) and 'composite' in text.lower(),'explicit selected fixed-request settlement refusal'
        if entry!='stars':assert text.startswith('error:') and (entry!='process' or result[1]==''),'selected refusal preserves check/process error interface'
        assert CHARGE not in text+caplog.text and 'synthetic-key' not in text+caplog.text
        return
    expected_result='already_delivered' if entry=='check_cached' else 'verified_now' if entry=='check_paid' else ('verified_now',TEXT) if entry=='process' else TEXT
    assert result==expected_result,'permitted selected settlement result and interface'
    after=rows(c);assert after[sibling]==before[sibling],'settlement sibling and colliding wallet invoice bytes retained'
    expected={i:dict(r) for i,r in before.items()};names=[e[0] for e in events]
    if entry=='check_cached':
        assert events==[] and dump(db)==snapshot,'permitted selected completed cache hit has no effects'
        return
    expected[iid].update(status='completed',updated_at=Clock.utcnow().isoformat())
    if entry=='check_paid':
        assert events==[('remote',True,dict(invoice),before),('verify',('synthetic-key',900,'remote-'+str(c.rid)),before),('claim',(iid,),{},before)],'selected paid check remote arguments then exact invoice claim before verified_now'
    elif entry=='process':
        assert names==['check','claim','deliver'],'process selected check claim then delivery handoff'
        assert events[0]==('check',True,dict(invoice),before),'process exact selected invoice at check handoff'
        assert events[1]==('claim',(iid,),{},before),'process callee performs actual selected claim'
        assert events[2]==('deliver',True,True,dict(invoice),True,expected),'process exact original invoice notifier and claimed persisted status at delivery'
    else:
        deliveries=[e for e in events if e[0]=='deliver'];claims=[e for e in events if e[0]=='claim']
        assert len(deliveries)==1 and len(claims)==1,'Stars one selected claim and one delivery'
        delivered=deliveries[0];claim=claims[0]
        assert delivered[1:3]==(True,True) and delivered[3]['id']==iid and delivered[3]['status']=='completed' and delivered[4] is True and delivered[-1][iid]['status']=='completed','Stars delivery observes actual selected claim and reread'
        assert claim[1:3]==((iid,),{}) and claim[-1][iid]['status']=='pending' and json.loads(claim[-1][iid]['meta'])==dict(META,charge_id=CHARGE),'Stars claim observes exact selected persisted charge and pending state'
        assert names==['read','merge','claim','read','deliver'],'Stars charge merge before claim then reread and delivery with same call counts'
        merged={i:dict(r) for i,r in before.items()};merged[iid].update(meta=json.dumps(dict(META,charge_id=CHARGE),ensure_ascii=False),updated_at=Clock.utcnow().isoformat())
        expected[iid]['meta']=merged[iid]['meta']
        assert events[0]==('read',(iid,),{},before) and events[1]==('merge',(iid,{'charge_id':CHARGE}),{},before),'Stars exact selected read and charge merge arguments'
        assert claim[-1]==merged and events[3]==('read',(iid,),{},expected),'Stars exact metadata at claim and claimed row at reread'
        assert delivered[3]==expected[iid] and delivered[-1]==expected,'Stars selected persisted delivery payload and retained metadata'
    assert after==expected,'only selected invoice status metadata timestamp changed exactly'
    assert non_invoice(dump(db))==non_invoice(snapshot),'settlement does not modify request order wallet history or other sequences'
