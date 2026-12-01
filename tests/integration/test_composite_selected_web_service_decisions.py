"""R39 actual owner users-permission routes bind custom product independently."""
import asyncio
import httpx
import pytest
from tests.integration.test_composite_admin_custom_mutations import webcustom,TARGET
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_selected_service_mutations import state
from tests.integration.test_composite_selected_service_reads import dump
from tests._harness.legacy_web import session_cookie,drain_tasks
MODES=('composite','legacy','absent','unrelated','null_product','collision','parent')
CASES=[(op,m) for op in ('delete','transfer') for m in MODES]

@pytest.mark.parametrize('operation,mode',CASES,ids=[f'{op}-{m}' for op,m in CASES])
def test_selected_web_decisions(webcustom,monkeypatch,caplog,operation,mode):
    c=webcustom;db=c.db;events=[]
    assert db.create_web_admin('other-owner','synthetic-hash',role='owner')==2
    db.add_or_update_user(TARGET+1,'other-recipient','Other recipient');db.add_or_update_user(BUYER+1,'other-owner','Other owner')
    cp=db.create_custom_config_product('Typed selected',c.server,flat_price_per_gb=1000)
    cp2=db.create_custom_config_product('Typed sibling',c.server,flat_price_per_gb=1500)
    sid2=db.add_panel_server('Other server','3xui','https://other-panel.example.invalid','synthetic','synthetic')
    assert cp==1 # same-number ordinary Stock product lives in a different namespace
    with db._get_conn() as conn:
        conn.execute('UPDATE custom_configs SET product_id=?,order_id=? WHERE id=?',(None if mode=='null_product' else cp,c.linked if mode=='parent' else None,c.custom))
        conn.execute('UPDATE custom_configs SET product_id=? WHERE id=?',(cp2,c.sibling))
    for name,marked in [('get_custom_config_product',{cp} if mode=='composite' else {cp2} if mode=='unrelated' else set()),('get_product',{cp} if mode=='collision' else set())]:
        original=getattr(db,name)
        def project(*a,_original=original,_marked=marked,**kw):
            row=_original(*a,**kw)
            if row is None:return None
            result=dict(row);result.pop('service_kind',None)
            if result['id'] in _marked:result['service_kind']='composite'
            elif mode=='legacy':result['service_kind']='legacy'
            return result
        monkeypatch.setattr(db,name,project)
    before=state(db,c.custom);sibling=state(db,c.sibling);snapshot=dump(db);server=dict(db.get_panel_server(c.server))
    original_admin=db.get_web_admin
    def authority(*a,**kw):
        row=original_admin(*a,**kw);events.append(('authority',a,dict(row) if row else None,dump(db)));return row
    monkeypatch.setattr(db,'get_web_admin',authority)
    for name in ('delete_owned_custom_config','transfer_custom_config','add_custom_config_history','log_admin_action'):
        original=getattr(db,name)
        def observe(*a,_name=name,_original=original,**kw):
            events.append((_name,a,state(db,c.custom),dump(db)));return _original(*a,**kw)
        monkeypatch.setattr(db,name,observe)
    class Provider:
        async def delete_user(self,name):events.append(('remote',name,state(db,c.custom),dump(db)))
    def provider(selected):events.append(('factory',dict(selected),state(db,c.custom),dump(db)));return Provider()
    monkeypatch.setattr(c.web,'get_provider',provider)
    notify=c.web.notify_user
    async def schedule(*a):
        events.append(('schedule',a,state(db,c.custom),dump(db)));return await notify(*a)
    monkeypatch.setattr(c.web,'notify_user',schedule)
    async def send(*a,**kw):events.append(('notification',a,kw,state(db,c.custom),dump(db)));return True
    monkeypatch.setattr(c.web,'tg_send',send)
    async def request():
        cookie=session_cookie(c.web.ADMIN_PANEL_SECRET,1,'owner','owner')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.web.app,raise_app_exceptions=False),base_url='http://panel.test') as client:
            url=f'/api/custom-configs/{c.custom}';headers={'Cookie':'panel_session='+cookie}
            response=await client.delete(url,headers=headers) if operation=='delete' else await client.post(url+'/transfer',headers=headers,json={'target_telegram_id':TARGET})
            await drain_tasks();return response
    response=asyncio.run(request())
    assert events[0][0:2]==('authority',(1,)) and events[0][2]['role']=='owner' and events[0][3]==snapshot,'real authenticated owner admission under actual users permission'
    if mode=='composite':
        assert [e[0] for e in events]==['authority'] and dump(db)==snapshot,'selected custom web decision crossed provider/owned SQL/history/audit/schedule boundary'
        assert response.status_code==403 and 'composite' in response.json().get('detail','').lower(),'explicit selected web decision refusal'
        assert before[0]['subscription_url'] not in response.text+caplog.text
        return
    assert response.status_code==200 and response.json()=={'status':'ok'},'permitted selected web decision remains allowed'
    assert state(db,c.sibling)==sibling,'web sibling owner fields and history retained'
    tail=events[1:]
    if operation=='delete':
        audit=(1,'custom_config_delete_admin',f'سرویس «alpha» کاربر {BUYER} حذف شد (پنل وب - owner)','user',BUYER)
        assert [e[0] for e in tail]==['factory','remote','delete_owned_custom_config','log_admin_action'],'web delete remote then owned local then audit'
        assert tail[0]==('factory',server,before,snapshot) and tail[1]==('remote','alpha',before,snapshot),'web exact selected provider server and username before local removal'
        assert tail[2]==('delete_owned_custom_config',(c.custom,BUYER),before,snapshot),'web exact selected owned deletion'
        assert state(db,c.custom)==(None,before[1]),'web deletion retains selected history'
        assert tail[3][1:3]==(audit,(None,before[1])),'web audit observes selected local deletion'
        if mode=='parent':assert db.get_order(c.linked)['user_deleted']==1
    else:
        detail=f'از {BUYER} به {TARGET} (پنل وب - owner)';row=dict(before[0],user_id=TARGET);history=before[1]+[('transfer',detail)]
        audit=(1,'custom_config_transfer',f'سرویس «alpha» از کاربر {BUYER} به {TARGET} منتقل شد (پنل وب)','user',BUYER)
        assert [e[0] for e in tail]==['transfer_custom_config','add_custom_config_history','log_admin_action','schedule','notification'],'web transfer owned SQL then history then audit then scheduled notification'
        assert tail[0]==('transfer_custom_config',(c.custom,BUYER,TARGET),before,snapshot),'web exact selected transfer ID owner and valid recipient'
        assert tail[1][1:3]==((c.custom,'transfer',detail),(row,before[1])),'web history observes committed exact transfer'
        assert tail[2][1:3]==(audit,(row,history)),'web attributed audit observes selected transfer history'
        text='📦 یک کانفیگ («alpha») از طرف مدیریت به حساب شما منتقل شد.\nبرای مشاهده، حساب کاربری ← سرویس‌ها و سفارش‌های من را ببینید.'
        assert tail[3][1:3]==((TARGET,text),(row,history)),'web exact recipient scheduling after history'
        logs,total=db.get_admin_logs()
        assert len(logs)==1 and tail[3][3]==dump(db),'web scheduling observes persisted attributed audit'
        assert tail[4][1:4]==((c.web.MAIN_TENANT.bot_token,TARGET,text),{},(row,history)) and tail[4][4]==dump(db),'web exact tenant recipient notification after attributed audit'
        assert state(db,c.custom)==(row,history),'web transfer preserves selected fields and complete history'
        if mode=='parent':assert db.get_order(c.linked)['user_deleted']==0
    logs,total=db.get_admin_logs();assert len(logs)==total==1
    assert tuple(logs[0][k] for k in ('admin_id','action','details','record_type','record_id'))==(*audit[:-1],str(audit[-1])),'web exact persisted attributed audit fields'
