"""B02 P03: own web and Telegram approval admission before real SQL claim."""
import asyncio
import copy
import json
from types import SimpleNamespace
import pytest
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.base import StorageKey
from tests._harness.legacy_bot import FakeUser,FakeMessage,FakeCallbackQuery,TelegramLog
from tests.integration.test_composite_admin_initial_supply import initial_supply,http
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,project,stored,OWNER,ADMIN,positive
import handlers_admin

@pytest.fixture
def approval(initial_supply,monkeypatch):
    c=initial_supply;c.storage=MemoryStorage();c.bot.id=77;c.log=TelegramLog()
    c.router=handlers_admin.create_admin_router(c.db,is_main_bot=True)
    c.tgkey=StorageKey(bot_id=77,chat_id=OWNER,user_id=OWNER)
    def tgstate():
        return copy.deepcopy({str(k):(v.state,v.data) for k,v in c.storage.storage.items()})
    c.tgstate=tgstate
    real=c.db.approve_reseller_request_payment
    def claim(*args,**kw):
        c.events.append(('claim',args,kw,c.snapshot()));return real(*args,**kw)
    monkeypatch.setattr(c.db,'approve_reseller_request_payment',claim)
    real_status=c.db.set_reseller_status
    def grant(*args,**kw):
        c.events.append(('grant',args,kw,c.snapshot()));return real_status(*args,**kw)
    monkeypatch.setattr(c.db,'set_reseller_status',grant)
    async def notice(uid,text,**kw):c.messages.append((uid,text,c.snapshot(),tgstate()))
    monkeypatch.setattr(c.web,'notify_user',notice);c.bot.send_message=notice
    return c

def prepare(c,mode,shape):
    req=stored(c,shape)
    c.db.set_reseller_request_status(req['id'],'awaiting_payment_review',reviewed_by=None)
    with c.db._get_conn() as conn:
        conn.execute('UPDATE reseller_requests SET bot_choice=?,price_toman=12000 WHERE id=?',(mode,req['id']))
    # Sibling request and requester FSM must survive all decisions.
    sibling=c.db.create_reseller_request(6102,0,'Sibling request',0,'fixed_product',c.sibling,2,bot_choice='dedicated')
    c.db.set_reseller_request_status(sibling,'awaiting_payment_review')
    c.events.clear();c.effects.clear();c.messages.clear();c.finalizers.clear()
    return dict(c.db.get_reseller_request(req['id'])),dict(c.db.get_reseller_request(sibling))

def enter(c,entry,rid):
    if entry=='web':return http(c,'POST',f'/api/reseller-requests/{rid}/approve-payment',{})
    async def scenario():
        await c.storage.set_state(c.tgkey,'preserved')
        await c.storage.set_data(c.tgkey,{'keep':7})
        call=FakeCallbackQuery(c.log,FakeUser(9001),f'resreq_payok:{rid}',FakeMessage(c.log,9001,caption='Synthetic payment'))
        return await c.router.propagate_event('callback_query',call,bot=c.bot,dispatcher=SimpleNamespace(storage=c.storage))
    return asyncio.run(scenario())

@pytest.mark.parametrize('entry',['web','telegram'])
@pytest.mark.parametrize('mode',['dedicated','none'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_approval_own_claim(approval,monkeypatch,entry,mode,marker):
    c=approval;req,sibling=prepare(c,mode,'single');project(c,monkeypatch,marker)
    before=c.snapshot();response=enter(c,entry,req['id'])
    if marker=='composite':
        assert c.events==[] and c.effects==[], 'composite approval reached own claim/audit/FSM/finalizer'
        assert c.snapshot()==before, 'composite approval changed SQL or requester FSM'
        assert c.finalizers==[]
        if entry=='web':assert response.status_code==403 and response.json()['detail']=='composite_unsupported' and c.messages==[]
        else:
            assert c.storage.storage[c.tgkey].state=='preserved' and c.storage.storage[c.tgkey].data=={'keep':7}
            assert any(e.kind=='callback_answer' and e.show_alert and 'composite' in (e.text or '').lower() for e in c.log.events)
            assert c.messages==[]
        return
    accepted(c,entry,mode,req,sibling)
    if entry=='web':assert response.status_code==200 and response.json()=={'ok':True}

def accepted(c,entry,mode,req,sibling):
    actor=ADMIN if entry=='web' else 9001
    events=[e for e in c.events if e[0] in ('claim','log_admin_action','fsm')]
    assert [e[0] for e in events]==['claim','log_admin_action']+(['fsm'] if entry=='web' and mode=='dedicated' else [])
    assert events[0][1:3]==((req['id'],actor),{}), 'exact approval claim target and actor'
    assert events[0][3]['requests'][0]['status']=='awaiting_payment_review'
    audit=events[1]
    assert audit[3]['requests'][0]['status']=='awaiting_bot_info' and audit[3]['requests'][0]['reviewed_by']==actor, 'claim must persist before approval audit'
    detail=f"درخواست #{req['id']} | کاربر {OWNER} | هزینه: 12,000"+(' (پنل وب - owner)' if entry=='web' else '')
    assert audit[1:3]==((actor,'reseller_request_payment_approve',detail),{}), 'exact approval audit actor action request price'
    snap=c.snapshot()
    assert snap['requests'][1]==sibling
    assert snap['audits']==[(actor,'reseller_request_payment_approve',detail,None,None)]
    current=snap['requests'][0]
    assert current['reviewed_by']==actor and current['id']==req['id'] and current['user_id']==OWNER
    assert c.messages and c.messages[0][0]==OWNER, 'approval recipient'
    if mode=='dedicated':
        assert current['status']=='awaiting_bot_info' and c.effects==[] and c.finalizers==[]
        if entry=='web':
            assert events[2][1:3]==((OWNER,'ResellerRequestFlow:waiting_bot_token',{'resreq_request_id':req['id']}),{})
            fsm=c.messages[0][2]['fsm'][0]
            assert fsm[0:2]==(OWNER,'ResellerRequestFlow:waiting_bot_token') and json.loads(fsm[2])=={'resreq_request_id':req['id']}, 'approval notice must observe persisted requester FSM'
        else:
            state=c.storage.storage[c.tgkey]
            assert state.state=='ResellerRequestFlow:waiting_bot_token' and state.data=={'keep':7,'resreq_request_id':req['id']}
            recorded=c.messages[0][3][str(c.tgkey)]
            assert recorded==(state.state,state.data), 'approval notice must observe persisted requester FSM'
        assert c.messages[0][2]['audits']==snap['audits'], 'audit must persist before approval notice'
        assert 'توکن' in c.messages[0][1] and len(c.messages)==1
    else:
        assert current['status']=='completed'
        assert c.state()[0]==[(OWNER,req['supply_product_id'],req['supply_qty'])], 'actual downstream finalizer grant'
        assert [e[0] for e in c.effects][-1]=='complete_reseller_request'
        assert all(m[2]['requests'][0]['status']=='completed' for m in c.messages), 'completion before publication'
        if entry=='web':
            assert len(c.finalizers)==1 and c.finalizers[0][0]['reviewed_by']==actor
            assert c.finalizers[0][1]['audits']==snap['audits'], 'audit must persist before actual finalizer'
        else:
            assert next(e for e in c.events if e[0]=='grant')[3]['audits']==snap['audits'], 'audit must persist before actual finalizer'
            assert c.effects[0][3][2][0]==(req['id'],'awaiting_bot_info')
        assert c.snapshot()['fsm']==c.events[0][3]['fsm']

@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite_first','composite_second'])
def test_web_approval_encoded_selector(approval,monkeypatch,marker):
    c=approval;req,sibling=prepare(c,'none','first' if marker=='composite_first' else 'list')
    composite=bool(marker and marker.startswith('composite'))
    project(c,monkeypatch,'composite' if composite else marker);before=c.snapshot()
    assert c.web._decode_reseller_supply_items(req['request_text'])==[]
    response=enter(c,'web',req['id'])
    if composite:
        assert c.events==[] and c.effects==[], 'composite approval reached own claim/audit/FSM/finalizer'
        assert c.snapshot()==before and not c.finalizers and not c.messages
        assert response.status_code==403 and response.json()['detail']=='composite_unsupported'
    else:
        assert response.status_code==200
        accepted(c,'web','none',req,sibling)
        assert c.db.get_reseller_product_credit(OWNER,c.p)==0, 'characterized compact parser drops second allocation'
