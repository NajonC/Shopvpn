"""R41/R42 actual authenticated web decisions and registered authorized rejection."""
import asyncio
import pytest
import httpx
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import renewal_engine
import handlers_admin
from tests.characterization.test_order_approval import shop,site,remote,OWNER,WEB_OWNER,BUYER
from tests._harness.legacy_bot import FakeCallbackQuery,FakeMessage,FakeUser,RecordingBot,TelegramLog,find_handler
from tests._harness.legacy_web import load_admin_panel,session_cookie,drain_tasks
from tests.integration.test_composite_ai_catalog_legacy import dump

NEGATIVES=('new_product','custom_target','custom_product','pool_target','pool_product')
CONTROLS=('new_legacy','new_absent','custom_legacy','pool_legacy','custom_null','new_collision','new_unrelated')
CASES=[(caller,case) for caller in ('approve','reject','telegram') for case in (*NEGATIVES,*CONTROLS)]

@pytest.mark.parametrize('caller,case',CASES,ids=[f'{a}-{b}' for a,b in CASES])
def test_selected_manual_review(shop,site,remote,monkeypatch,caplog,caller,case):
    db=shop.db;web=load_admin_panel();events=[]
    other=BUYER+1;db.add_or_update_user(other,'other','Other');db.add_wallet_credit(BUYER,2000);db.add_wallet_credit(other,5000)
    cp=db.create_custom_config_product('Selected typed',shop.server_id,flat_price_per_gb=1000)
    cp2=db.create_custom_config_product('Unrelated typed',shop.server_id,flat_price_per_gb=2000)
    cc=db.add_custom_config(BUYER,shop.server_id,'renewed',10,30,'https://selected.example.invalid/custom',product_id=None if case=='custom_null' else cp,expires_at='2030-01-01T00:00:00')
    sibling_cc=db.add_custom_config(other,shop.server_id,'sibling',99,60,'https://sibling.example.invalid/custom',product_id=cp2,expires_at='2030-01-01T00:00:00')
    with db._get_conn() as conn:
        pool=conn.execute('SELECT id FROM configs ORDER BY id LIMIT 1').fetchone()[0]
        conn.execute("UPDATE configs SET is_used=1,assigned_user_id=?,expires_at='2030-01-01T00:00:00' WHERE id=?",(BUYER,pool))
    branch='new' if case.startswith('new') else 'pool' if case.startswith('pool') else 'custom'
    oid=db.create_custom_config_order(BUYER,20,'created',shop.server_id,1000,wallet_used=300,custom_product_id=cp,custom_duration_days=30) if branch=='new' else db.create_renewal_order(BUYER,'config' if branch=='pool' else 'custom',pool if branch=='pool' else cc,'full',20,30,1000,wallet_used=300)
    sibling_order=db.create_custom_config_order(other,20,'othercreated',shop.server_id,1000,wallet_used=300,custom_product_id=cp2)
    for name in ('get_custom_config_product','get_custom_config_owned','get_config_by_id','get_product'):
        original=getattr(db,name)
        def project(*args,_name=name,_original=original,**kw):
            row=_original(*args,**kw)
            if row is None:return None
            row=dict(row);row.pop('service_kind',None);ident=args[0]
            marked=(_name=='get_custom_config_product' and ident==cp and case in {'new_product','custom_product'}) or (_name=='get_custom_config_owned' and ident==cc and case=='custom_target') or (_name=='get_config_by_id' and ident==pool and case=='pool_target') or (_name=='get_product' and ident==1 and case in {'pool_product','new_collision'}) or (_name=='get_custom_config_product' and ident==cp2 and case=='new_unrelated')
            if marked:row['service_kind']='composite'
            elif case.endswith('legacy'):row['service_kind']='legacy'
            return row
        monkeypatch.setattr(db,name,project)
    def state():
        with db._get_conn() as conn:
            orders=tuple(tuple(conn.execute('SELECT status,wallet_used,final_price,user_id FROM orders WHERE id=?',(i,)).fetchone()) for i in (oid,sibling_order))
            configs=tuple(tuple(r) for r in conn.execute('SELECT id,user_id,username,volume_gb,duration_days,subscription_url,order_id FROM custom_configs ORDER BY id'))
            histories=tuple(tuple(r) for r in conn.execute('SELECT custom_config_id,event_type,detail FROM custom_config_history ORDER BY id'))
            pools=tuple(tuple(r) for r in conn.execute('SELECT id,assigned_user_id,expires_at FROM configs ORDER BY id'))
            audit=tuple(tuple(r) for r in conn.execute('SELECT admin_id,action,details,record_type,record_id FROM admin_logs ORDER BY id'))
        return orders,(db.get_wallet_credit(BUYER),db.get_wallet_credit(other)),configs,histories,pools,audit
    before_sql=dump(db);before=state()
    for name in ('claim_order','reject_order','add_wallet_credit','approve_custom_config_order','approve_renewal_order','add_custom_config','apply_custom_config_renewal','extend_pool_config_expiry','add_custom_config_history','log_admin_action'):
        original=getattr(db,name)
        def observe(*a,_name=name,_original=original,**kw):
            events.append((_name,a,kw,state()));return _original(*a,**kw)
        monkeypatch.setattr(db,name,observe)
    class Provider:
        async def create_user(self,**kw):
            events.append(('create',kw,state()));from types import SimpleNamespace
            return SimpleNamespace(username=kw['username'],subscription_url='https://created.example.invalid/custom')
        async def update_user(self,name,**kw):events.append(('update',name,kw,state()))
        async def get_user_usage(self,name):events.append(('usage',name,state()));return {'data_limit_bytes':26*1024**3}
    def provider(server):events.append(('provider',dict(server),state()));return Provider()
    monkeypatch.setattr(web,'get_provider',provider);monkeypatch.setattr(renewal_engine,'get_provider',provider)
    notify=web.notify_user
    async def notification(*a):events.append(('notify',a,state()));return await notify(*a)
    monkeypatch.setattr(web,'notify_user',notification)
    async def delivery(*a,**kw):events.append(('delivery',a,kw,state()))
    monkeypatch.setattr(web,'deliver_config_to_user_web',delivery)
    async def tg_send(*a,**kw):events.append(('web_send',a,kw,state()));return True
    monkeypatch.setattr(web,'tg_send',tg_send)
    log=TelegramLog()
    class Bot(RecordingBot):
        async def send_message(self,uid,text,**kw):events.append(('bot_send',uid,text,state()));return await super().send_message(uid,text,**kw)
    class Message(FakeMessage):
        async def edit_caption(self,**kw):events.append(('caption',kw,state()));return await super().edit_caption(**kw)
    class Call(FakeCallbackQuery):
        async def answer(self,*a,**kw):events.append(('answer',a,kw,state()));return await super().answer(*a,**kw)
    async def run():
        if caller=='telegram':
            router=handlers_admin.create_admin_router(db,is_main_bot=True)
            handler=find_handler(router,'callback_query','cb_order_reject')
            # Exercise the actual registered filter and actual authorized handler.
            registered=[h for h in router.callback_query.handlers if h.callback is handler];assert len(registered)==1
            call=Call(log,FakeUser(OWNER),f'order_reject:{oid}',Message(log,OWNER,caption='Synthetic receipt'))
            ok,_=await registered[0].check(call);assert ok,'registered order_reject filter accepts exact callback'
            await handler(call,Bot(log));return None
        cookie=session_cookie(web.ADMIN_PANEL_SECRET,*WEB_OWNER)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app,raise_app_exceptions=False),base_url='http://panel.test') as client:
            response=await client.post(f'/api/orders/{oid}/{caller}',headers={'Cookie':'panel_session='+cookie})
        await drain_tasks();return response
    response=asyncio.run(run());names=[e[0] for e in events]
    if case in NEGATIVES:
        business=[e for e in events if e[0]!='answer']
        assert business==[] and dump(db)==before_sql,'selected manual review crossed own claim/reject/refund/publication boundary'
        if caller=='telegram':assert len(log.events)==1 and log.events[0].show_alert and 'composite' in log.events[0].text.lower(),'explicit registered selected refusal'
        else:assert response.status_code==403 and 'composite' in response.json().get('detail','').lower(),'explicit authenticated selected refusal'
        assert 'https://selected.example.invalid' not in str(log.events)+(response.text if response else '')+caplog.text
        return
    after=state();assert after[0][1]==before[0][1] and after[1][1]==5000,'equal amount sibling order and wallet preserved'
    if caller!='telegram':assert response.status_code==200 and response.json()=={'ok':True},'permitted authenticated manual decision'
    reject=caller!='approve';assert after[0][0]==('rejected' if reject else 'approved',300,700,BUYER),'exact selected decision status and terms'
    assert after[1]==(2300 if reject else 2000,5000),'exact selected refund and sibling wallet'
    if reject:
        assert names[:3]==['reject_order','add_wallet_credit','log_admin_action'],'reject selected status/refund before attributed audit'
        assert events[0][1:3]==((oid,),{}) and events[0][-1]==before,'exact pending selected rejection'
        assert events[1][1:3]==((BUYER,300),{}) and events[1][-1][0][0][0]=='rejected','refund selected buyer after rejection'
        assert after[2:5]==before[2:5],'rejection preserves services history and pool siblings'
        if caller=='reject':
            assert names==['reject_order','add_wallet_credit','log_admin_action','notify','web_send'],'web refund audit then scheduling and customer publication'
            assert events[3][1]==(BUYER,'⛔️ سفارش شما رد شد. در صورت کسر از کیف پول، مبلغ برگشت داده شد.') and events[3][-1]==after,'web selected notice after refund and audit'
        else:
            assert names==['reject_order','add_wallet_credit','log_admin_action','bot_send','caption','answer','bot_send'],'telegram refund audit buyer then admin result order'
            assert events[3][1:3]==(BUYER,'❌ متاسفانه رسید ارسالی شما تایید نشد. در صورت اشتباه لطفاً با پشتیبانی در ارتباط باشید.') and events[3][-1]==after,'telegram selected buyer notice after refund and audit'
            assert events[4][1]=={'caption':'Synthetic receipt\n\n❌ رد شد.'} and events[5][1]==('سفارش رد شد.',) and events[6][1]==OWNER,'telegram exact selected admin result'
        expected_audit=(OWNER,'order_reject',f'سفارش #{oid} | کاربر {BUYER}',None,None) if caller=='telegram' else (1,'order_reject',f'سفارش #{oid} رد شد (پنل وب - owner)','order',str(oid))
        assert after[5]==(expected_audit,),'exact attributed rejection audit'
    else:
        assert names[0]=='claim_order' and events[0][1:3]==((oid,),{}) and events[0][-1]==before,'exact pending selected claim'
        approval='approve_custom_config_order' if branch=='new' else 'approve_renewal_order'
        assert names.index(approval)<names.index('log_admin_action')<names.index('notify')<names.index('web_send'),'approval attributed audit then selected customer publication'
        approve_event=next(e for e in events if e[0]==approval);assert approve_event[1:3]==((oid,),{}),'exact selected approval id'
        notice=next(e for e in events if e[0]=='notify');assert notice[1]==(BUYER,'✅ کانفیگ شخصی شما ساخته شد!' if branch=='new' else '✅ سرویس شما با موفقیت تمدید شد.') and notice[-1]==after,'exact selected approval notice after persisted audit'
        if branch=='new':
            assert names==['claim_order','provider','create','approve_custom_config_order','add_custom_config','add_custom_config_history','log_admin_action','notify','web_send','delivery'],'web actual custom provisioning dispatch order'
            assert next(e for e in events if e[0]=='create')[1]==dict(username='created',volume_gb=20,duration_days=db.get_custom_config_settings()['duration_days']),'web exact custom provision arguments'
            assert after[2][-1][1:]==(BUYER,'created',20,db.get_custom_config_settings()['duration_days'],'https://created.example.invalid/custom',oid),'selected provision persisted'
        elif branch=='custom':
            assert names==['claim_order','provider','update','usage','apply_custom_config_renewal','add_custom_config_history','approve_renewal_order','log_admin_action','notify','web_send'],'web actual full custom renewal dispatch order'
            assert next(e for e in events if e[0]=='update')[1:3]==('renewed',dict(add_volume_gb=20,add_days=30,reset_usage=True,preserve_remaining=True)),'web full renewal exact remote arguments'
            assert after[2][0][3:5]==(26,60) and after[2][1]==before[2][1],'web returned cap persisted and sibling retained'
        else:
            assert names==['claim_order','extend_pool_config_expiry','approve_renewal_order','log_admin_action','notify','web_send'],'web actual full pool renewal dispatch order'
            assert next(e for e in events if e[0]=='extend_pool_config_expiry')[1:3]==((pool,BUYER,30),{}),'web exact owned pool renewal arguments'
            assert after[4][0]==(pool,BUYER,'2030-01-31T00:00:00') and after[4][1:]==before[4][1:],'web selected pool expiry and sibling retained'
        expected_action='order_approve' if branch=='new' else 'renewal_approve'
        assert len(after[5])==1 and after[5][0][0:2]==(1,expected_action) and after[5][0][-2:]==('order',str(oid)),'exact attributed approval audit target'
