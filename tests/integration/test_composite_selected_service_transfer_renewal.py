"""R37/R38: typed custom product admission at actual signed transfer/renewal routes."""
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import renewal_engine
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN,_call,mini
from tests.integration.test_composite_selected_service_reads import USER,OTHER,seed,dump,auth_delta
from tests.integration.test_composite_selected_service_mutations import state
TARGET=5203
PRICE=20000
OPS=('transfer','plans','checkout')
MODES=('composite','legacy','absent','unrelated','null_product','collision','parent')
CASES=[(op,m,3000) for op in OPS for m in MODES]+[('checkout',m,w) for m,w in [('zero_wallet',0),('equal_wallet',PRICE),('excess_wallet',25000)]]

def orders(db):
    with db._get_conn() as c:return [dict(r) for r in c.execute('SELECT * FROM orders ORDER BY id')]

def checkout_state(db,cc):return (db.get_wallet_credit(USER),orders(db),state(db,cc))

@pytest.mark.parametrize('operation,mode,wallet',CASES,ids=[f'{op}-{m}' for op,m,w in CASES])
def test_selected_transfer_renewal(mini,monkeypatch,caplog,operation,mode,wallet):
    s=seed(mini,monkeypatch,'history',mode);db=s.db;events=s.events
    for uid in (TARGET,TARGET+1):db.add_or_update_user(uid,f'u{uid}','Recipient')
    db.add_wallet_credit(USER,wallet);db.add_wallet_credit(5102,45000)
    sid2=db.add_panel_server('Other server','3xui','https://other-panel.example.invalid','synthetic','synthetic')
    if not s.siblings:
        cp2=db.create_custom_config_product('Other typed product',sid2,flat_price_per_gb=1000)
        s.siblings.append(db.add_custom_config(USER,sid2,'sibling_user',7,40,OTHER,product_id=cp2))
    foreign=db.add_custom_config(5102,sid2,'foreign_user',7,40,'https://sub.example.invalid/foreign')
    category=db.add_category('Plans')
    p1=db.add_product(category,'Selected plan',PRICE,duration_days=45,is_auto_provision=True,auto_provision_volume_gb=22,provision_server_id=s.sid)
    p2=db.add_product(category,'Other allowed plan',35000,duration_days=60,is_auto_provision=True,auto_provision_volume_gb=40,provision_server_id=s.sid)
    inactive=db.add_product(category,'Inactive',55000,is_auto_provision=True,provision_server_id=s.sid)
    with db._get_conn() as c:c.execute('UPDATE products SET is_active=0 WHERE id=?',(inactive,))
    db.add_product(category,'Stock only',60000,provision_server_id=s.sid)
    db.add_product(category,'Other server plan',70000,is_auto_provision=True,provision_server_id=sid2)
    before=state(db,s.cc);siblings={key:state(db,key) for key in [*s.siblings,foreign]};oldorders=orders(db)
    s.before=dump(db);events.clear()
    def observe(name):
        original=getattr(db,name)
        def call(*a,**kw):
            events.append((name,a,checkout_state(db,s.cc),dump(db)))
            return original(*a,**kw)
        monkeypatch.setattr(db,name,call)
    for name in ('transfer_custom_config','add_custom_config_history','add_wallet_credit','create_renewal_order'):observe(name)
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,**kw):events.append(('notification',url,kw,checkout_state(db,s.cc),dump(db)))
    monkeypatch.setattr(mini.server.aiohttp,'ClientSession',Session)
    flags=mini.server._payment_flags
    def publish(*a,**kw):
        result=flags(*a,**kw);events.append(('publication',a[1:],kw,checkout_state(db,s.cc),dict(result)));return result
    monkeypatch.setattr(mini.server,'_payment_flags',publish)
    class Provider:
        async def update_user(self,name,**kw):events.append(('remote',name,kw,checkout_state(db,s.cc)))
        async def get_user_usage(self,name):return {'data_limit_bytes':29*1024**3}
    def provider(server):events.append(('factory',dict(server),checkout_state(db,s.cc)));return Provider()
    monkeypatch.setattr(renewal_engine,'get_provider',provider)
    url=f'/api/custom-configs/{s.cc}/'+{'transfer':'transfer','plans':'renewal-full-plans','checkout':'renew-full'}[operation]
    kw={'json':{'target_telegram_id':TARGET}} if operation=='transfer' else {'json':{'product_id':p1}} if operation=='checkout' else {}
    code,result=_call(mini.server,'GET' if operation=='plans' else 'POST',url,token=MAIN_TOKEN,tg_id=USER,**kw)
    assert events[0]==('auth',MAIN_TOKEN,USER),'actual signed selected owner authentication'
    if mode=='composite':
        assert [e[0] for e in events]==['auth'] and dump(db)==s.before,'selected custom transfer/renewal crossed auth/SQL/publication boundary'
        assert code==403 and 'composite' in result.get('detail','').lower(),'explicit selected transfer/renewal reason'
        assert 'SECRET-SELECTED' not in str(result)+caplog.text
        return
    assert code==200,'permitted selected transfer/renewal remains allowed'
    assert events[1]==('upsert',(USER,'u5101','U'),s.before),'one exact upsert before selected effects'
    assert len([e for e in events if e[0]=='auth'])==len([e for e in events if e[0]=='upsert'])==1
    for key,value in siblings.items():assert state(db,key)==value,'sibling owner/history retained'
    assert db.get_wallet_credit(5102)==45000,'other owner wallet retained'
    tail=events[2:];after_auth=auth_delta(s.before)
    if operation=='transfer':
        detail=f'از {USER} به {TARGET}';newrow=dict(before[0],user_id=TARGET);newhistory=before[1]+[('transfer',detail)]
        assert [e[0] for e in tail]==['transfer_custom_config','add_custom_config_history','notification'],'transfer then history then recipient publication'
        assert tail[0]==('transfer_custom_config',(s.cc,USER,TARGET),(wallet,oldorders,before),after_auth),'exact selected transfer ID/actor/recipient'
        assert tail[1][1:3]==((s.cc,'transfer',detail),(wallet,oldorders,(newrow,before[1]))),'history observes exact committed transfer'
        text='📦 یک کانفیگ («selected_user») از طرف کاربر دیگری به حساب شما منتقل شد.\nبرای مشاهده، حساب کاربری ← سرویس‌ها و سفارش‌های من را ببینید.'
        assert tail[2][1:4]==(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',{'json':{'chat_id':TARGET,'text':text}},(wallet,oldorders,(newrow,newhistory))),'exact tenant recipient notification after history'
        assert state(db,s.cc)==(newrow,newhistory) and result=={'status':'ok'},'exact transfer response and retained fields/history'
    elif operation=='plans':
        assert tail==[] and dump(db)==after_auth,'plans publish without business writes'
        assert result==[{'id':p1,'name':'Selected plan','price':PRICE,'original_price':None,'discount_percent':None,'volume_gb':22,'duration_days':45},{'id':p2,'name':'Other allowed plan','price':35000,'original_price':None,'discount_percent':None,'volume_gb':40,'duration_days':60}],'exact active auto plans on selected server'
    else:
        used=min(wallet,PRICE);remaining=wallet-used;neworders=orders(db);new=[o for o in neworders if o['id'] not in {x['id'] for x in oldorders}]
        assert len(new)==1 and all(o in neworders for o in oldorders),'one selected renewal order and retained parent orders'
        order=new[0];expected=(USER,0,1,'custom',s.cc,'full',22,45,PRICE,used,PRICE-used,'approved' if used==PRICE else 'pending')
        assert tuple(order[k] for k in ('user_id','product_id','is_renewal','renewal_target_kind','renewal_target_id','renewal_mode','renewal_add_volume_gb','renewal_add_days','base_price','wallet_used','final_price','status'))==expected,'exact persisted selected renewal order'
        lead=['add_wallet_credit'] if used else []
        assert [e[0] for e in tail[:len(lead)+1]]==lead+['create_renewal_order'],'wallet debit precedes selected order checkout'
        if used:assert tail[0]==('add_wallet_credit',(USER,-used),(wallet,oldorders,before),after_auth),'exact actor and min wallet debit before order'
        create=tail[len(lead)]
        assert create[1:3]==((USER,'custom',s.cc,'full',22,45,PRICE,used),(remaining,oldorders,before)),'exact checkout arguments after persisted debit'
        assert db.get_wallet_credit(USER)==remaining,'exact final wallet min debit'
        if used<PRICE:
            assert [e[0] for e in tail]==lead+['create_renewal_order','publication'],'persist checkout before payment publication'
            pub=tail[-1]
            assert pub[1]==(PRICE-used,None) and pub[2]=={'tenant':mini.server.Tenant(db,MAIN_TOKEN,'')} and pub[3]==(remaining,neworders,before),'publication sees exact wallet and selected order'
            assert result==dict(status='pending_payment',order_id=order['id'],final_price=PRICE-used,card_number=db.get_setting('card_number'),card_holder=db.get_setting('card_holder'),**pub[4]),'exact pending payment response'
            assert state(db,s.cc)==before
        else:
            assert [e[0] for e in tail]==lead+['create_renewal_order','factory','remote','add_custom_config_history'],'wallet paid checkout retains real renewal dispatch'
            pending=dict(order,status='pending',updated_at=None)
            assert tail[-3][1]==dict(db.get_panel_server(s.sid)),'selected renewal provider server'
            assert tail[-2][1:3]==('selected_user',{'add_volume_gb':22,'add_days':45,'reset_usage':True,'preserve_remaining':True}),'selected real renewal target and plan'
            for event in tail[-3:-1]:
                assert event[-1][0]==remaining and event[-1][1][-1]==pending and event[-1][2]==before,'remote observes exact persisted debit and pending order'
            assert result=={'status':'approved','order_id':order['id'],'message':'✅ سرویس شما با موفقیت تمدید شد.'}
            row,hist=state(db,s.cc);assert (row['user_id'],row['volume_gb'],row['duration_days'],row['subscription_url'])==(USER,29,75,before[0]['subscription_url']) and [h[0] for h in hist]==[h[0] for h in before[1]]+['renewal']
