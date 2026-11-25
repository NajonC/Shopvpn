"""R28/R29: independent compact later-item settlement and typed handoff.

The typed dispatch seam is permissive. Real conditional SQL/tier effects are
retained at both finalizers; only outgoing Telegram HTTP/IO is replaced.
"""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings, callback_rows
use_synthetic_bot_settings()
import extra_gateway_payment as egp
from tests.characterization.test_unsupported_surfaces import _load_miniapp, MAIN_TOKEN
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker
from tests.integration.test_composite_ai_catalog_legacy import dump


@pytest.mark.parametrize('entry', ['extra', 'deliver', 'web'])
@pytest.mark.parametrize('marker', ['later', 'legacy', None, 'unrelated', 'nonfixed'])
def test_settlement_later(initial_supply, monkeypatch, entry, marker):
    c=initial_supply; req=produced(c); rid=req['id']; c.stored_rid=rid
    c.db.set_reseller_request_status(rid, 'awaiting_payment', price_toman=120000)
    sibling=c.db.create_reseller_request(6102, 0, 'Untouched', tier_code='gold')
    c.db.set_reseller_request_status(sibling, 'awaiting_payment')
    select_marker(c,marker)
    if marker=='nonfixed':
        c.db.set_reseller_request_status(rid,'awaiting_payment',supply_model='volume_credit',supply_product_id=None,supply_qty=None,request_text='Freeform request')
        with c.db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?",(rid,))
            conn.execute("UPDATE products SET service_kind='composite'")
    oid=c.db.create_order(6102,c.decoy,999); assert oid==rid, 'same-number order is unrelated'
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(oid,))
    c.db.add_wallet_credit(OWNER,777);c.db.add_wallet_credit(6102,888)
    c.db.create_extra_invoice('zarinpal','reseller_request',99999,6102,1)
    iid=c.db.create_extra_invoice('zarinpal','reseller_request',rid,6102,120000)
    invoice=c.db.get_extra_invoice(iid)
    assert invoice['id']!=rid and invoice['user_id']!=OWNER
    selected_before=dict(c.db.get_reseller_request(rid));old_sibling=dict(c.db.get_reseller_request(sibling));old_order=dict(c.db.get_order(oid))
    server=_load_miniapp(c.tmp);tenant=SimpleNamespace(bot_token=MAIN_TOKEN,tenant_id='synthetic-tenant',db=c.db)
    trace=[];sent=[];handoffs=[];tier_reads=[]
    real_complete=c.db.complete_reseller_request_gateway_payment
    def complete(*a,**kw):
        trace.append(('sql',a,kw,dict(c.db.get_reseller_request(rid))));return real_complete(*a,**kw)
    monkeypatch.setattr(c.db,'complete_reseller_request_gateway_payment',complete)
    real_switch=c.db.switch_agent_tier
    def switch(*a,**kw):
        trace.append(('tier',a,kw,dict(c.db.get_reseller_request(rid))));return real_switch(*a,**kw)
    monkeypatch.setattr(c.db,'switch_agent_tier',switch)
    real_tier=c.db.get_reseller_tier
    def tier(*a,**kw):
        tier_reads.append((a,kw,dict(c.db.get_reseller_request(rid))));return real_tier(*a,**kw)
    monkeypatch.setattr(c.db,'get_reseller_tier',tier)
    class Bot:
        async def send_message(self,*a,**kw):
            sent.append(('bot',a,kw,dict(c.db.get_reseller_request(rid))))
    bot=Bot()
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):return False
        async def post(self,url,json):
            sent.append(('http',url,json,dict(c.db.get_reseller_request(rid))))
    monkeypatch.setattr(server.aiohttp,'ClientSession',Session)
    if entry=='deliver':
        async def downstream(db,selected_bot,selected_invoice):
            handoffs.append((db,selected_bot,dict(selected_invoice),dump(db)));return 'permitted handoff'
        monkeypatch.setattr(egp,'_finalize_reseller',downstream)
    async def wrong(*a,**kw):raise AssertionError('wrong order/topup settlement dispatch')
    monkeypatch.setattr(egp.abangateway_payment,'finalize_paid_order',wrong)
    monkeypatch.setattr(egp.abangateway_payment,'finalize_paid_topup',wrong)
    before=dump(c.db);c.events.clear();c.effects.clear();c.messages.clear()
    def invoke():
        fn=egp.deliver if entry=='deliver' else egp._finalize_reseller if entry=='extra' else server._complete_reseller_gateway_payment
        return asyncio.run(fn(c.db,tenant if entry=='web' else bot,invoice))
    error=None
    try:result=invoke()
    except ValueError as exc:error=str(exc);result=None
    if marker=='later':
        assert trace==[] and sent==[] and handoffs==[] and tier_reads==[] and dump(c.db)==before, 'composite later settlement reached SQL/tier/notice/handoff'
        assert (error if entry=='web' else result)=='composite_unsupported', 'explicit later settlement composite reason'
        return
    assert error is None, 'permitted settlement remains allowed'
    assert dict(c.db.get_order(oid))==old_order and dict(c.db.get_reseller_request(sibling))==old_sibling, 'unrelated colliding order and sibling retained'
    assert (c.db.get_wallet_credit(OWNER),c.db.get_wallet_credit(6102))==(777,888), 'settlement has no wallet delta'
    if entry=='deliver':
        assert result=='permitted handoff' and handoffs==[(c.db,bot,dict(invoice),before)], 'exact typed selected invoice handoff before effects'
        assert trace==[] and sent==[] and tier_reads==[] and dump(c.db)==before
        return
    row=dict(c.db.get_reseller_request(rid))
    assert len(sent)==1 and sent[0][-1]==row, 'selected settlement SQL committed before notice'
    assert [t[:3] for t in trace]==[('sql',(rid,),{}),('tier',(OWNER,'gold'),{})], 'exact selected SQL tier target and owner'
    assert trace[0][3]==selected_before and trace[1][3]['status']=='awaiting_bot_info', 'selected SQL committed before tier effect'
    assert (row['id'],row['user_id'],row['tier_code'],row['status'])==(rid,OWNER,'gold','awaiting_bot_info'), 'exact selected paid request state'
    assert tier_reads and all(a==('gold',) and kw=={} and snap['status']=='awaiting_bot_info' for a,kw,snap in tier_reads), 'selected tier access follows committed SQL'
    assert {k:v for k,v in row.items() if k not in ('status','updated_at')}=={k:v for k,v in selected_before.items() if k not in ('status','updated_at')}, 'settlement retains selected fields'
    text='✅ پرداخت هزینه 🥇 طلایی تایید شد!\n\nحالا توکن بات نمایندگی خودتان را از @BotFather ارسال کنید تا فعال‌سازی ادامه پیدا کند:'
    if entry=='extra':
        assert result=='' and sent[0][0:2]==('bot',(OWNER,text)), 'exact selected extra requester and payload'
        assert callback_rows(sent[0][2]['reply_markup'])==[[f'resreq_continue:{rid}']], 'exact selected extra continuation'
    else:
        expected={'chat_id':OWNER,'text':text,'reply_markup':{'inline_keyboard':[[{'text':'🚀 ادامه فعال‌سازی نمایندگی','callback_data':f'resreq_continue:{rid}'}]]}}
        assert result is True and sent[0][0:3]==('http',f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',expected), 'exact tenant token selected requester and continuation'
    retained=dump(c.db);trace.clear();sent.clear();tier_reads.clear()
    assert invoke()==(False if entry=='web' else '✅ این پرداخت قبلاً ثبت شده است.'), 'already-settled return preserved'
    assert [t[:3] for t in trace]==[('sql',(rid,),{})] and sent==[] and tier_reads==[] and dump(c.db)==retained, 'already-settled has no repeat tier or notice'
