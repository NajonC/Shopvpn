"""T050iv/iw actual send_message plus manual topup task lifecycle, synthetic HTTP."""
import asyncio
import json
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from admin_panel import telegram_notify as transport
from tests.integration.test_composite_admin_topup import prepare as approve_prepare,ADMIN,logs,assert_isolated
from tests.integration.test_composite_admin_reject_topup import prepare as reject_prepare,NOTICE
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER
from tests.integration.test_composite_miniapp_plisio_topup import isolated,state
from tests.integration.test_composite_direct_reject_topup import selected

def http(mp,status=200,fault=None):
    h=SimpleNamespace(events=[],requests=[],fault=fault,status=status,gate=None)
    def step(name):
        h.events.append(name)
        if h.fault==name:raise RuntimeError('synthetic HTTP fault: '+name)
    class Response:
        async def __aenter__(self):
            step('response_enter')
            if h.gate is not None:await h.gate.wait()
            return self
        async def __aexit__(self,*args):step('response_exit');return False
        @property
        def status(self):step('status');return h.status
        async def json(self):raise AssertionError('send_message must not read JSON response')
    class Session:
        def __init__(self):step('session_ctor')
        async def __aenter__(self):step('session_enter');return self
        async def __aexit__(self,*args):step('session_exit');return False
        def post(self,url,**kw):
            h.requests.append((url,kw));step('post');return Response()
    mp.setattr(transport.aiohttp,'ClientSession',Session)
    return h

def request(text='پیام مصنوعی',parse=None,markup=None):
    payload={'chat_id':5101,'text':text}
    if parse:payload['parse_mode']=parse
    if markup:payload['reply_markup']=json.dumps(markup,ensure_ascii=False)
    return payload

def check_request(h,payload):
    assert len(h.requests)==1
    url,kw=h.requests[0];assert url=='https://api.telegram.org/botsynthetic-admin-token/sendMessage'
    assert kw['json']==payload and set(kw)=={'json','timeout'} and kw['timeout'].total==10

@pytest.mark.parametrize('token',[None,'','synthetic-admin-token'])
@pytest.mark.parametrize('parse',[None,'HTML'])
@pytest.mark.parametrize('markup',[None,{}, {'inline_keyboard':[[{'text':'مصنوعی','callback_data':'synthetic'}]]}])
def test_transport_payload_token_and_repeated_calls(monkeypatch,token,parse,markup):
    h=http(monkeypatch)
    async def run():
        for _ in range(2):
            h.events.clear();h.requests.clear()
            assert await transport.send_message(token,5101,'پیام مصنوعی',parse,markup) is bool(token)
            if token:
                check_request(h,request(parse=parse,markup=markup))
                assert h.events==['session_ctor','session_enter','post','response_enter','status','response_exit','session_exit']
            else:assert h.events==[] and h.requests==[]
    asyncio.run(run())

@pytest.mark.parametrize('status',[200,201,204,400,429,500])
def test_transport_exact_http_status_without_body(monkeypatch,status):
    h=http(monkeypatch,status)
    assert asyncio.run(transport.send_message('synthetic-admin-token',5101,'پیام مصنوعی')) is (status==200)
    check_request(h,request())

@pytest.mark.parametrize('fault',['session_ctor','session_enter','post','response_enter','status','response_exit','session_exit'])
def test_transport_fault_false_and_explicit_retry(monkeypatch,caplog,fault):
    h=http(monkeypatch,fault=fault)
    assert asyncio.run(transport.send_message('synthetic-admin-token',5101,'پیام مصنوعی')) is False
    assert h.events.count(fault)==1
    records=[r for r in caplog.records if r.name=='admin_panel.telegram_notify']
    assert len(records)==1 and records[0].getMessage()=='ارسال پیام تلگرام به 5101 ناموفق بود'
    assert type(records[0].exc_info[1]) is RuntimeError and str(records[0].exc_info[1])=='synthetic HTTP fault: '+fault
    h.fault=None;h.requests.clear();h.events.clear()
    assert asyncio.run(transport.send_message('synthetic-admin-token',5101,'پیام مصنوعی')) is True
    check_request(h,request())

@pytest.mark.parametrize('action',['approve','reject'])
@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('scenario',['ok','http429','session_enter','post','blocked','cancel'])
def test_manual_topup_background_transport_and_nonrecovery(mini,monkeypatch,tmp_path,action,marker,scenario):
    m=mini
    (approve_prepare if action=='approve' else reject_prepare)(m,monkeypatch,tmp_path,marker=marker)
    # Restore actual sender after synthetic setup. Only the aiohttp boundary is replaced.
    monkeypatch.setattr(m.web,'tg_send',transport.send_message)
    h=http(monkeypatch,429 if scenario=='http429' else 200,scenario if scenario in ['session_enter','post'] else None)
    row=selected(m);before=isolated(m)
    async def run():
        loop=asyncio.get_running_loop();tasks=[]
        def factory(loop,coro,context=None):
            task=asyncio.Task(coro,loop=loop,context=context);tasks.append(task);return task
        old=loop.get_task_factory();loop.set_task_factory(factory)
        try:
            if scenario in ['blocked','cancel']:h.gate=asyncio.Event()
            result=await getattr(m.web,'api_'+action+'_topup')(m.tid,admin=ADMIN)
            assert result=={'ok':True} and h.events==[] # caller returns before transport starts
            assert len(tasks)==1 and not tasks[0].done()
            assert selected(m)['status']==('approved' if action=='approve' else 'rejected')
            assert m.db.get_wallet_credit(BUYER)==(2011 if action=='approve' else 777)
            assert len(logs(m))==1 and logs(m)[0][1]=='topup_'+action
            await asyncio.sleep(0)
            if scenario in ['blocked','cancel']:
                assert not tasks[0].done() and h.events[-1]=='response_enter'
                if scenario=='cancel':tasks[0].cancel()
                else:h.gate.set()
            results=await asyncio.gather(*tasks,return_exceptions=True)
            if scenario=='cancel':assert type(results[0]) is asyncio.CancelledError
            else:assert results==[scenario in ['ok','blocked']]
            payload=request('✅ شارژ کیف پول شما به مبلغ 1,234 تومان تایید شد.' if action=='approve' else NOTICE)
            if scenario=='session_enter':assert h.requests==[]
            else:check_request(h,payload)
            persisted=state(m);audit=logs(m);calls=list(h.requests);events=list(h.events)
            with pytest.raises(HTTPException) as err:await getattr(m.web,'api_'+action+'_topup')(m.tid,admin=ADMIN)
            assert err.value.status_code==400 and err.value.detail==('قبلاً بررسی شده است.' if action=='approve' else 'یافت نشد یا قبلاً بررسی شده.')
            await asyncio.sleep(0)
            assert len(tasks)==1 and h.requests==calls and h.events==events and state(m)==persisted and logs(m)==audit
        finally:loop.set_task_factory(old)
    asyncio.run(run())
    assert selected(m)['receipt_file_id']==row['receipt_file_id'] and not m.admin_messages
    assert_isolated(m,before)
