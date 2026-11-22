"""B02/P02 C03/C16: actual signed quote/reject/cancel, real SQL and FSM."""
import json
import pytest
from tests.integration.test_composite_admin_initial_supply import initial_supply,http
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,project,stored,OWNER,ADMIN

@pytest.fixture
def decisions(initial_supply,monkeypatch):
    c=initial_supply
    c.db.set_setting('card_to_card_enabled','1')
    # Select an actual enabled nonwallet catalog method (card is normally enabled).
    methods=[m for m in c.db.get_payment_methods_catalog() if m['enabled'] and m['key']!='wallet']
    assert methods
    c.method=methods[0]['key']
    for name in ['quote_reseller_request','reject_reseller_request','admin_cancel_reseller_request']:
        real=getattr(c.db,name)
        def observe(*args,_name=name,_real=real,**kw):
            c.events.append((_name,args,kw,c.snapshot()));return _real(*args,**kw)
        monkeypatch.setattr(c.db,name,observe)
    async def tg_send(token,uid,text,**kw):
        c.messages.append((uid,text,c.snapshot(),kw))
    monkeypatch.setattr(c.web,'tg_send',tg_send)
    return c

@pytest.mark.parametrize('action',['quote','reject','cancel'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','nonfixed','composite'])
def test_web_request_decision(decisions,monkeypatch,action,marker):
    c=decisions
    req=stored(c,'single',volume=marker=='nonfixed')
    status='awaiting_bot_info' if action=='cancel' else 'pending_review'
    c.db.set_reseller_request_status(req['id'],status,reviewed_by=None)
    sibling=c.db.create_reseller_request(6102,0,'untouched sibling',0,'fixed_product',c.sibling,2,bot_choice='dedicated')
    sibling=dict(c.db.get_reseller_request(sibling))
    project(c,monkeypatch,marker)
    c.events.clear();c.effects.clear();c.messages.clear()
    before=c.snapshot()
    body={'price_toman':12000,'panel_server_id':c.panel,'payment_methods':[c.method]} if action=='quote' else {'reason':'  Synthetic review reason  ','kind':'rejected'} if action=='reject' else {}
    response=http(c,'POST',f"/api/reseller-requests/{req['id']}/{action}",body)
    if marker=='composite':
        assert c.events==[] and c.effects==[], 'composite request decision reached own persistence/FSM/audit/notice'
        assert c.snapshot()==before and c.messages==[], 'composite request decision changed request/sibling/FSM/publication'
        assert response.status_code==403 and response.json()['detail']=='composite_unsupported'
        return
    assert response.status_code==200 and response.json()=={'ok':True}, 'permitted request decision'
    snap=c.snapshot();target=snap['requests'][0]
    assert snap['requests'][1]==sibling, 'sibling retained'
    mutation={'quote':'quote_reseller_request','reject':'reject_reseller_request','cancel':'admin_cancel_reseller_request'}[action]
    filtered=[e for e in c.events if e[0] in (mutation,'fsm','log_admin_action')]
    assert [e[0] for e in filtered]==[mutation]+(['fsm'] if action=='cancel' else [])+['log_admin_action'], 'exact decision persistence FSM audit order'
    args={'quote':(req['id'],12000,c.panel,ADMIN,None,None,[c.method]),'reject':(req['id'],'rejected',ADMIN,'Synthetic review reason'),'cancel':(req['id'],ADMIN)}[action]
    assert filtered[0][1:3]==(args,{}), 'exact decision target price panel methods reason actor'
    expected_status={'quote':'awaiting_payment','reject':'rejected','cancel':'cancelled'}[action]
    assert target['id']==req['id'] and target['user_id']==OWNER
    assert target['status']==expected_status and target['reviewed_by']==ADMIN, 'exact persisted decision status reviewer'
    if action=='quote':
        assert target['price_toman']==12000 and target['panel_server_id']==c.panel and json.loads(target['payment_methods'])==[c.method], 'exact persisted quote price panel methods'
    if action=='reject':assert target['reject_reason']=='Synthetic review reason'
    if action=='cancel':
        assert filtered[1][1:3]==((OWNER,None,{}),{}), 'exact requester FSM clear'
        assert filtered[1][3]['requests'][0]['status']=='cancelled', 'cancellation must persist before FSM clear'
        assert snap['fsm'][0]==(OWNER,None,'{}')
        assert snap['fsm'][1]==before['fsm'][1], 'other requester FSM retained'
    else:assert snap['fsm']==before['fsm']
    audit=filtered[-1]
    assert audit[3]['requests'][0]==target, 'decision must persist before audit'
    assert audit[3]['fsm']==snap['fsm'], 'FSM must clear before audit'
    audit_action={'quote':'reseller_request_quote','reject':'reseller_request_reject','cancel':'reseller_request_admin_cancel'}[action]
    detail=f"درخواست #{req['id']} | کاربر {OWNER}"+(' | هزینه: 12,000' if action=='quote' else ' | وضعیت: rejected | دلیل: Synthetic review reason' if action=='reject' else '')+' (پنل وب - owner)'
    assert audit[1:3]==((ADMIN,audit_action,detail),{}), 'exact decision audit actor action request reason'
    assert snap['audits']==[(ADMIN,audit_action,detail,None,None)]
    assert len(c.messages)==1 and c.messages[0][0]==OWNER, 'exact decision recipient'
    notice=c.messages[0]
    assert notice[2]['requests']==snap['requests'] and notice[2]['audits']==snap['audits'] and notice[2]['fsm']==snap['fsm'], 'notice must observe persisted decision FSM audit'
    if action=='quote':
        assert notice[3]=={'reply_markup':{'inline_keyboard':[[{'text':'💳 انتخاب روش پرداخت','callback_data':f"resreq_pay:{req['id']}"}]]}}, 'exact actionable quote callback'
        assert '#'+str(req['id']) in notice[1] and '12,000' in notice[1]
    elif action=='reject':assert notice[1]==f"❌ متاسفانه درخواست نمایندگی شما (#{req['id']}) رد شد.\n\nدلیل: Synthetic review reason"
    else:assert notice[1]==f"⚪️ درخواست نمایندگی شما (#{req['id']}) توسط مدیریت کنسل شد."
