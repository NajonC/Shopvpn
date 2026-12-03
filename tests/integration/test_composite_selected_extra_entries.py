"""R48/R49 actual registered entries with permissive, observed downstream callers."""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from aiogram import Router
import extra_gateway_user as user
import extra_gateway_payment as egp
from tests.integration.test_composite_selected_extra_request_sql import request_sql,seed,rows,add,BUYER
from tests.integration.test_composite_ai_catalog_legacy import dump
MODES=('protected','legacy','unrelated_order','wallet_collision','unrelated_request','nonfixed')
CASES=[(entry,mode) for entry in ('pre','success','callback') for mode in MODES]
TEXT='selected registered result';CHARGE='telegram-charge-batch90';PROGRESS='در حال بررسی وضعیت پرداخت...'

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_extra_entries(request_sql,monkeypatch,caplog,entry,mode):
    c=request_sql;db=c.db;seed(c,mode)
    if mode=='nonfixed':
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.selected,))
            conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(c.rid,))
    kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request';key='zarinpal' if entry=='callback' else 'tgstars'
    sibling=add(c,'wallet_topup',c.rid,'pending',key);iid=add(c,kind,c.rid,'pending',key)
    invoice=dict(db.get_extra_invoice(iid));snapshot=dump(db);events=[];reads=[]
    real_read=db.get_extra_invoice
    def read(*a,**kw):reads.append((a,kw));return real_read(*a,**kw)
    monkeypatch.setattr(db,'get_extra_invoice',read)
    async def notifier(*a):events.append(('notify',a,rows(c)))
    monkeypatch.setitem(egp._order_notifiers,id(db),notifier)
    class Bot:
        async def send_message(self,recipient,text,**kw):events.append(('bot_send',recipient,text,kw))
    bot=Bot()
    async def payable(dbarg,row):events.append(('payable',dbarg is db,dict(row)));return True
    async def stars(dbarg,botarg,selected_id,payer,amount,currency,charge,notify=None):
        events.append(('stars',dbarg is db,botarg is bot,selected_id,payer,amount,currency,charge,notify is notifier,rows(c)));return TEXT
    async def process(dbarg,botarg,row,notify=None):
        events.append(('process',dbarg is db,botarg is bot,dict(row),notify is notifier,rows(c)))
        # Guarded downstream refusal still cannot excuse an early progress acknowledgment.
        return ('error:composite downstream refusal','') if mode=='protected' else ('verified_now',TEXT)
    monkeypatch.setattr(egp,'ref_still_payable',payable);monkeypatch.setattr(egp,'process_stars_payment',stars);monkeypatch.setattr(egp,'process_invoice',process)
    actor=SimpleNamespace(id=BUYER)
    class Message:
        from_user=actor;chat=SimpleNamespace(id=BUYER)
        successful_payment=SimpleNamespace(invoice_payload=f'xg:{iid}',total_amount=901,currency='XTR',telegram_payment_charge_id=CHARGE)
        async def answer(self,text,**kw):events.append(('message',self.chat.id,text,kw))
    message=Message()
    async def query_answer(**kw):events.append(('query',BUYER,kw))
    query=SimpleNamespace(invoice_payload=f'xg:{iid}',from_user=actor,total_amount=901,currency='XTR',answer=query_answer)
    async def callback_answer(text=None,**kw):events.append(('callback',BUYER,text,kw))
    call=SimpleNamespace(data=f'xgw_check:{iid}',from_user=actor,message=message,answer=callback_answer)
    async def invoke():
        router=Router();user.register_early(router,db,True)
        observer,name,event={'pre':('pre_checkout_query','stars_pre_checkout',query),'success':('message','stars_successful_payment',message),'callback':('callback_query','cb_check_extra_gateway',call)}[entry]
        handlers=[h for h in getattr(router,observer).handlers if h.callback.__name__==name]
        assert len(handlers)==1,'actual selected registered entry exists exactly once'
        accepted,_=await handlers[0].check(event)
        assert accepted,'actual selected payload matches registered handler filters'
        if entry=='pre':await handlers[0].callback(event)
        else:await handlers[0].callback(event,bot)
    asyncio.run(invoke())
    assert dump(db)==snapshot,'registered entries and permissive downstream retain all selected sibling request order wallet bytes'
    if mode=='protected':
        assert not any(e[0] in ('stars','process','bot_send','notify') or (e[0]=='query' and e[2].get('ok') is True) or (e[0]=='callback' and e[2]==PROGRESS) for e in events),'selected registered refusal precedes authorization progress and processor'
        answers=[e for e in events if e[0] in ('query','message','callback')]
        assert len(answers)==1 and ('composite' in str(answers[0]).lower()),'explicit selected registered composite refusal'
        if entry=='pre':assert answers[0][1]==BUYER and answers[0][2].get('ok') is False,'selected precheckout refusal belongs to payer'
        elif entry=='callback':assert answers[0][1]==BUYER and answers[0][3].get('show_alert') is True,'selected callback refusal alerts caller'
        else:assert answers[0][1]==BUYER,'selected successful-payment refusal belongs to payer'
        assert CHARGE not in str(answers)+caplog.text and 'remote-' not in str(answers)+caplog.text
        return
    if entry=='pre':
        assert events==[('payable',True,invoice),('query',BUYER,{'ok':True})],'permitted precheckout exact selected payable lookup then positive payer authorization'
    elif entry=='success':
        assert events==[('stars',True,True,iid,BUYER,901,'XTR',CHARGE,True,rows(c)),('message',BUYER,TEXT,{})],'permitted successful payment exact invoice payer amount currency charge notifier before payer result'
    else:
        assert events==[('callback',BUYER,PROGRESS,{}),('process',True,True,invoice,True,rows(c)),('message',BUYER,TEXT,{})],'permitted callback progress exact selected invoice notifier then caller result'
    assert all(a==((iid,),{}) for a in reads),'registered selected invoice lookup uses payload id not reference or sibling'
