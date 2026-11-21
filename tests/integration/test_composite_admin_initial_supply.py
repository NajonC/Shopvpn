"""B01/P01 C01+C02: actual authenticated PATCH, initial POST and helper, real SQL/FSM."""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,project,OWNER,ADMIN
from tests._harness.legacy_web import session_cookie
from tests.integration.test_composite_ai_catalog_legacy import dump

@pytest.fixture
def initial_supply(fulfillment,monkeypatch):
    c=fulfillment;c.events=[];c.traversal=[];c.finalizers=[]
    # Real cross-process FSM writer redirected to an owned synthetic SQLite file.
    monkeypatch.setattr(c.web,'DB_PATH',str(c.tmp/'mainflow'))
    c.web._set_main_bot_fsm_state(OWNER,'preserved',{'keep':7})
    c.web._set_main_bot_fsm_state(6102,'other',{'keep':9})
    def fsm():
        with sqlite3.connect(str(c.tmp/'mainflow.fsm.sqlite3')) as conn:
            return conn.execute('SELECT chat_id,state,data FROM fsm_storage ORDER BY chat_id').fetchall()
    c.fsm=fsm
    def snapshot():
        with c.db._get_conn() as conn:
            requests=[dict(r) for r in conn.execute('SELECT * FROM reseller_requests ORDER BY id')]
            audits=[tuple(r) for r in conn.execute('SELECT admin_id,action,details,record_type,record_id FROM admin_logs ORDER BY id')]
        return {'credit':c.state()[0],'logs':c.state()[1],'requests':requests,'audits':audits,'fsm':fsm()}
    c.snapshot=snapshot
    for name in ('update_user_profile','set_reseller_status','set_reseller_supply_model','adjust_reseller_product_credit','set_reseller_panel','create_reseller_request','log_admin_action','set_reseller_request_status'):
        real=getattr(c.db,name)
        def observe(*args,_name=name,_real=real,**kw):
            c.events.append((_name,args,kw,snapshot()))
            return _real(*args,**kw)
        monkeypatch.setattr(c.db,name,observe)
    real_fsm=c.web._set_main_bot_fsm_state
    def observe_fsm(*args,**kw):
        c.events.append(('fsm',args,kw,snapshot()));return real_fsm(*args,**kw)
    monkeypatch.setattr(c.web,'_set_main_bot_fsm_state',observe_fsm)
    real_provision=c.web._provision_reseller_tier
    async def observe_helper(*args,**kw):
        c.traversal.append((args[0],args[1]['code'],kw));return await real_provision(*args,**kw)
    monkeypatch.setattr(c.web,'_provision_reseller_tier',observe_helper)
    real_finalize=c.web._finalize_no_bot_reseller_request_web
    async def observe_finalizer(req,*args):
        c.finalizers.append((dict(req),snapshot()));return await real_finalize(req,*args)
    monkeypatch.setattr(c.web,'_finalize_no_bot_reseller_request_web',observe_finalizer)
    async def notice(uid,text,**kw):c.messages.append((uid,text,snapshot()))
    monkeypatch.setattr(c.web,'notify_user',notice)
    yield c


def http(c,method,path,body):
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.web.app,raise_app_exceptions=False),base_url='http://panel.test') as client:
            return await client.request(method,path,json=body,headers={'Cookie':'panel_session='+session_cookie(c.web.ADMIN_PANEL_SECRET,ADMIN,'owner','owner')})
    return asyncio.run(scenario())


@pytest.mark.parametrize('shape',['single','list'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_patch_supply_before_profile_credit_audit(initial_supply,monkeypatch,shape,marker):
    c=initial_supply
    c.db.set_reseller_status(OWNER,True);c.db.set_reseller_supply_model(OWNER,'volume_credit',None)
    c.db.grant_reseller_product_credit(OWNER,c.p,3);c.db.grant_reseller_product_credit(OWNER,c.sibling,9)
    c.db.grant_reseller_product_credit(6102,c.p,11)
    with c.db._get_conn() as conn:conn.execute('DELETE FROM reseller_credit_log')
    c.events.clear();c.effects.clear();project(c,monkeypatch,marker)
    body={'owner_name':'Changed owner','enabled':False,'supply_model':'fixed_product','panel_server_id':c.panel}
    if shape=='single':body['supply_product_id']=c.p
    else:body['supply_products']=[{'product_id':c.sibling,'qty':9},{'product_id':c.p,'qty':7}]
    before=dump(c.db);fsm_before=c.fsm()
    response=http(c,'PATCH',f'/api/resellers/{OWNER}',body)
    if marker=='composite':
        assert c.events==[] and c.effects==[], 'composite PATCH reached profile/status/supply/credit/panel/audit'
        assert dump(c.db)==before and c.fsm()==fsm_before and c.messages==[]
        assert response.status_code==403 and response.json()['detail']=='composite_unsupported'
        return
    assert response.status_code==200 and response.json()=={'ok':True}
    selected=3 if shape=='single' else 7
    expected_credit=sorted([(OWNER,c.p,selected),(OWNER,c.sibling,9),(6102,c.p,11)])
    expected_log=[] if shape=='single' else [(OWNER,0,'تنظیم چندمحصولی نمایندگی از پنل مدیریت',ADMIN)]
    audit=[e for e in c.events if e[0]=='log_admin_action']
    assert len(audit)==1, 'PATCH must write exactly one attributed audit'
    assert audit[0][3]['credit']==expected_credit and audit[0][3]['logs']==expected_log, 'PATCH credit/log must persist before audit'
    assert audit[0][1:3]==((ADMIN,'reseller_level2_edit',f'ویرایش نماینده {OWNER} (پنل وب - owner)','reseller',OWNER),{})
    names=[e[0] for e in c.events]
    assert names==['update_user_profile','set_reseller_status','set_reseller_supply_model']+([] if shape=='single' else ['adjust_reseller_product_credit'])+['set_reseller_panel','log_admin_action']
    assert c.events[0][1:3]==((OWNER,),{'first_name':'Changed owner'})
    assert c.events[1][1:3]==((OWNER,False),{})
    assert c.events[2][1:3]==((OWNER,'fixed_product',c.p if shape=='single' else c.sibling),{})
    if shape=='list':assert c.events[3][1:3]==((OWNER,c.p,4),{'admin_id':ADMIN,'reason':'تنظیم چندمحصولی نمایندگی از پنل مدیریت'})
    assert c.events[-2][1:3]==((OWNER,c.panel),{})
    assert c.snapshot()['credit']==expected_credit and c.snapshot()['logs']==expected_log
    assert c.snapshot()['audits']==[(ADMIN,'reseller_level2_edit',f'ویرایش نماینده {OWNER} (پنل وب - owner)','reseller',str(OWNER))]
    assert c.db.get_user(OWNER)['first_name']=='Changed owner' and not c.db.is_reseller(OWNER)
    assert c.db.get_reseller_supply(OWNER)['product_id']==(c.p if shape=='single' else c.sibling)
    assert c.fsm()==fsm_before and c.messages==[]


@pytest.mark.parametrize('entry',['route','helper'])
@pytest.mark.parametrize('shape,branch',[('single','dedicated'),('list','none')])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_initial_supply_before_request_audit_fsm(initial_supply,monkeypatch,entry,shape,branch,marker):
    c=initial_supply
    c.db.update_reseller_tier('gold',is_enabled=1,has_dedicated_bot=int(branch=='dedicated'),has_web_panel=0,has_miniapp=0)
    tier=dict(c.db.get_reseller_tier('gold'));assert tier['model']=='fixed_product'
    decoy=c.db.create_reseller_request(6102,1,'Decoy',supply_model='volume_credit',bot_choice='dedicated')
    assert decoy==1 and not c.db.is_reseller(OWNER) and c.db.get_open_reseller_request(OWNER) is None
    c.events.clear();c.effects.clear();project(c,monkeypatch,marker)
    body={'tier_code':'gold','panel_server_id':c.panel,'note':'Synthetic initial'}
    items=[{'product_id':c.p,'quantity':4}] if shape=='single' else [{'product_id':c.sibling,'quantity':2},{'product_id':c.p,'quantity':4}]
    if shape=='single':body.update(supply_product_id=c.p,supply_qty=4)
    else:body['supply_items']=items
    before=dump(c.db);fsm_before=c.fsm()
    if entry=='route':
        response=http(c,'POST',f'/api/users/{OWNER}/make-reseller',body)
        status=response.status_code;result=response.json()
    else:
        async def scenario():
            try:
                result=await c.web._provision_reseller_tier(OWNER,tier,c.web.MakeResellerBody(**body),Request({'type':'http','headers':[],'scheme':'http','server':('panel.test',80),'path':'/'}),{'id':ADMIN,'username':'owner'},is_change=False)
                return 200,result
            except HTTPException as exc:return exc.status_code,{'detail':exc.detail}
        status,result=asyncio.run(scenario())
    assert c.traversal==[(OWNER,'gold',{'is_change':False})], 'initial wrapper/helper traversal must remain real'
    if marker=='composite':
        assert c.events==[] and c.effects==[], 'composite initial supply reached request/audit/status/FSM/grant'
        assert dump(c.db)==before and c.fsm()==fsm_before and c.messages==[] and c.finalizers==[]
        assert status==403 and result=={'detail':'composite_unsupported'}
        return
    assert status==200 and result=={'ok':True,'request_id':2}
    expected_text='Synthetic initial [[RESSELLER_SUPPLY_ITEMS:'+json.dumps(items,separators=(',',':'))+']]'
    req=dict(c.db.get_reseller_request(2));assert req
    assert (req['user_id'],req['supply_model'],req['supply_product_id'],req['supply_qty'],req['request_text'],req['bot_choice'],req['reviewed_by'],req['panel_server_id'])==(OWNER,'fixed_product',items[0]['product_id'],items[0]['quantity'],expected_text,branch,ADMIN,c.panel), 'exact persisted initial primary/list/reviewer/panel'
    assert dict(c.db.get_reseller_request(decoy))['status']=='pending_review'
    audit=[e for e in c.events if e[0]=='log_admin_action'];assert len(audit)==1
    # Positive existence precedes indexing, so audit-before-create is an assertion
    # failure rather than a TypeError/None dereference.
    rows=[r for r in audit[0][3]['requests'] if r['id']==2]
    assert len(rows)==1, 'initial request must persist before audit'
    assert rows[0]['request_text']==expected_text and rows[0]['user_id']==OWNER
    assert audit[0][1:3]==((ADMIN,'reseller_make_direct',f'کاربر {OWNER} مستقیم نماینده شد (درخواست #2) (پنل وب - owner)','user',OWNER),{})
    first=c.events[0]
    assert first[0]=='create_reseller_request' and first[1]==(OWNER,0,expected_text,0,'fixed_product',items[0]['product_id'],items[0]['quantity'],branch,0,0,'gold') and first[2]=={}
    if branch=='dedicated':
        assert [e[0] for e in c.events]==['create_reseller_request','log_admin_action','set_reseller_request_status','fsm']
        event=c.events[-1];assert event[1:3]==((OWNER,'ResellerRequestFlow:waiting_bot_token',{'resreq_request_id':2}),{})
        assert event[3]['requests'][1]['reviewed_by']==ADMIN and event[3]['requests'][1]['status']=='awaiting_bot_info'
        assert c.fsm()==[(OWNER,'ResellerRequestFlow:waiting_bot_token','{"resreq_request_id": 2}'),(6102,'other','{"keep": 9}')]
        assert req['status']=='awaiting_bot_info' and c.finalizers==[] and c.snapshot()['credit']==[]
        assert len(c.messages)==1 and c.messages[0][0]==OWNER and 'توکن' in c.messages[0][1]
        assert c.messages[0][2]['fsm']==c.fsm(), 'initial notification must observe persisted requester FSM'
    else:
        assert len(c.finalizers)==1 and c.finalizers[0][0]['id']==2
        assert c.finalizers[0][1]['requests'][1]['status']=='awaiting_payment_review'
        assert c.finalizers[0][1]['audits']==[(ADMIN,'reseller_make_direct',f'کاربر {OWNER} مستقیم نماینده شد (درخواست #2) (پنل وب - owner)','user',str(OWNER))]
        assert req['status']=='completed' and c.fsm()==fsm_before
        # Reuse accepted P04 legacy compact-list characterization; no new C05 family.
        assert c.snapshot()['credit']==[(OWNER,c.sibling,2)] and c.db.get_reseller_product_credit(OWNER,c.p)==0
        assert c.messages and c.messages[0][0]==OWNER and all(m[2]['requests'][1]['status']=='completed' for m in c.messages)
