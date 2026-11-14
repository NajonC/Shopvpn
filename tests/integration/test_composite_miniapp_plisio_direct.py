"""T050gx/gy independent signed Plisio DIRECT caller, real provision/factory/SQL."""
from types import SimpleNamespace
import pytest
import panel_providers
import direct_panel_provision as direct
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_plisio_inline_stock import prepare as stock_prepare,invoke,logs,business
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row
LINK='https://subscription.example.invalid/plisio-direct/'


def prepare(m,mp,representation='dict',kind=None,marker='product',quantity=2,days=17,volume=10,scenario='success'):
    stock_prepare(m,mp,representation,kind,marker,quantity)
    m.sid=m.db.add_panel_server('Synthetic','3xui','https://panel.example.invalid','synthetic-user','synthetic-pass')
    with m.db._get_conn() as c:
        c.execute('UPDATE products SET is_auto_provision=1,provision_server_id=?,auto_provision_volume_gb=?,duration_days=? WHERE id=?',(m.sid,volume,days,m.pid))
        c.execute('UPDATE orders SET config_name=? WHERE id=?',('chosen',m.oid))
        if scenario=='inactive':c.execute('UPDATE panel_servers SET is_active=0 WHERE id=?',(m.sid,))
    m.remote={};m.calls=[];m.args=[]
    for name in ['add_custom_config','approve_order_auto','list_admins']:
        old=getattr(m.db,name)
        def wrapped(*a,_old=old,_name=name,**kw):
            m.events.append(_name);m.args.append((_name,a,kw))
            if m.fault==_name:raise RuntimeError('synthetic inline fault')
            return _old(*a,**kw)
        mp.setattr(m.db,name,wrapped)
    class Provider:
        def __init__(self,server):
            m.events.append('factory');assert server['id']==m.sid
            if m.fault=='factory':raise panel_providers.PanelError('synthetic panel fault')
        async def create_user(self,u,v,d):
            m.events.append('create');m.calls.append(('create',u,v,d));n=sum(x[0]=='create' for x in m.calls)
            if m.fault=='create' or m.fault in {'second','rollback','unexpected'} and n==2:
                raise (RuntimeError if m.fault=='unexpected' else panel_providers.PanelError)('synthetic panel fault')
            m.remote[u]=(v,d);return SimpleNamespace(username=u,subscription_url=LINK+u)
        async def delete_user(self,u):
            m.events.append('delete');m.calls.append(('delete',u))
            if m.fault=='rollback':raise panel_providers.PanelError('synthetic delete fault')
            m.remote.pop(u,None)
    mp.setitem(panel_providers.PROVIDERS,'3xui',Provider)
    mp.setattr(direct.random,'choices',lambda alphabet,k:['z']*k)
    if scenario=='lost_claim':
        m.db.claim_order(m.oid);old=m.db.get_order
        def stale(oid,_old=old):
            row=_old(oid)
            if row is None:return None
            row=dict(row)
            if oid==m.oid:row['status']='pending'
            return as_row(row,representation)
        mp.setattr(m.db,'get_order',stale)
    if scenario=='prior':m.db.approve_order_auto(m.oid)
    class Session:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,json):
            m.messages.append((url,json))
            if m.fault=='admin_all' or m.fault=='admin_first' and json['chat_id']==9001 or m.fault=='notify' and json['chat_id']==BUYER:raise RuntimeError('synthetic notify fault')
    mp.setattr(m.server.aiohttp,'ClientSession',Session)
    m.events.clear();m.fault=None


def rows(m):return [dict(x) for x in m.db.get_custom_configs_for_user(BUYER)]
def state(m):
    with m.db._get_conn() as c:return {t:[tuple(r) for r in c.execute('SELECT * FROM '+t)] for t in ['orders','configs','users','products','custom_configs','custom_config_history','panel_servers']}
def repeat(m):
    before=state(m);remote=dict(m.remote);m.events.clear();m.messages.clear();m.delivery.clear();m.photos.clear();m.fault=None
    assert invoke(m)=={'status':'already_completed'} and m.error is None and not m.background
    assert m.events==['log_webhook_event'] and state(m)==before and m.remote==remote and not m.messages and not m.delivery and not m.photos and len(logs(m))==2


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('prior',[False,True])
def test_composite_direct_before_log_and_provider(mini,monkeypatch,representation,marker,prior):
    m=mini;prepare(m,monkeypatch,representation,'composite',marker,scenario='prior' if prior else 'success');before=dump(m.db)
    for _ in range(2):
        invoke(m)
        assert not m.events and dump(m.db)==before and not m.remote and not m.messages and not m.delivery and not m.photos,'missing T053 independent Plisio DIRECT admission'
        assert isinstance(m.error,HTTPException) and m.error.status_code==403 and 'composite' in m.error.detail.lower(),'missing T053 explicit DIRECT refusal'
        assert all(x not in m.error.detail for x in [LINK,'chosen','synthetic-pass']) and not m.background


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('quantity,days,volume',[(0,0,0),(2,17,10),(2,None,10)])
def test_direct_effects_and_repeat(mini,monkeypatch,representation,kind,quantity,days,volume):
    m=mini;prepare(m,monkeypatch,representation,kind,quantity=quantity,days=days,volume=volume)
    assert invoke(m)=={'status':'ok'} and m.error is None and not m.background
    q=quantity or 1;d=30 if days is None else days;users=['chosen'] if q==1 else ['chosen_1','chosen_2']
    assert m.events==['log_webhook_event','update_crypto_invoice_status','claim_order','factory']+['create']*q+['add_custom_config']*q+['approve_order_auto','reward_referrer_if_first_purchase']
    assert m.calls==[('create',u,volume,d) for u in users] and m.remote=={u:(volume,d) for u in users}
    assert len(rows(m))==q
    for r,u in zip(sorted(rows(m),key=lambda x:x['id']),users):
        assert {k:r[k] for k in ['username','user_id','panel_server_id','order_id','volume_gb','duration_days','subscription_url','source','product_id']}==dict(username=u,user_id=BUYER,panel_server_id=m.sid,order_id=m.oid,volume_gb=volume,duration_days=d,subscription_url=LINK+u,source='direct_product',product_id=None)
        assert (r['expires_at'] is None)==(d==0)
        assert [(h['event_type'],h['detail']) for h in m.db.get_custom_config_history(r['id'])]==[('purchase',f'{volume} گیگ / {d} روز')]
    assert m.db.get_order(m.oid)['status']=='approved' and m.get_invoice(m.iid)['status']=='completed'
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==23400 and m.db.get_user(BUYER)['referral_first_purchase_rewarded']==1
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',dict(chat_id=BUYER,text='✅ پرداخت کریپتو تایید شد!\n📦 محصول: Mini Stock'))]
    assert [text for _,_,text in m.delivery if 'لینک اشتراک شما' in text]==[f'🔗 لینک اشتراک شما (برای کپی):\n`{LINK+u}`' for u in users]
    assert len(m.photos)==q and all(t==MAIN_TOKEN and uid==BUYER and data.startswith(b'\x89PNG') for t,uid,data,_,_ in m.photos)
    assert all(t==MAIN_TOKEN and uid==BUYER for t,uid,_ in m.delivery)
    assert m.delivery[-1][2]=='💰 مبلغ کل پرداخت\u200cشده: 180,000 تومان'+(f' ({q} عدد کانفیگ)' if q>1 else '')
    repeat(m)


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['inactive','factory','create','second','rollback','unexpected','add_custom_config','approve_order_auto','reward_referrer_if_first_purchase','notify','delivery','lost_claim','prior','release_order_claim','list_admins','admin_first','admin_all'])
def test_direct_fault_persistence_fresh_retry(mini,monkeypatch,representation,scenario):
    m=mini;prepare(m,monkeypatch,representation,scenario='inactive' if scenario in {'release_order_claim','list_admins','admin_first','admin_all'} else scenario);m.fault=scenario
    result=invoke(m);fatal=scenario in {'factory','unexpected','approve_order_auto','reward_referrer_if_first_purchase','release_order_claim','list_admins'}
    assert result==(None if fatal else {'status':'ok'})
    assert (type(m.error),str(m.error))==((panel_providers.PanelError,'synthetic panel fault') if scenario=='factory' else (RuntimeError,'synthetic panel fault') if scenario=='unexpected' else (RuntimeError,'synthetic inline fault') if fatal else (type(None),'None'))
    base=['log_webhook_event','update_crypto_invoice_status'];full=base+['claim_order','factory','create','create','add_custom_config','add_custom_config','approve_order_auto','reward_referrer_if_first_purchase']
    short={'inactive':base+['claim_order'],'release_order_claim':base+['claim_order'],'list_admins':base+['claim_order'],'admin_first':base+['claim_order'],'admin_all':base+['claim_order'],'create':full[:5],'second':full[:6]+['delete'],'rollback':full[:6]+['delete']}
    expected=short[scenario]+['release_order_claim']+([] if scenario=='release_order_claim' else ['list_admins']) if scenario in short else base if scenario=='prior' else full[:3] if scenario=='lost_claim' else full[:4] if scenario=='factory' else full[:6] if scenario=='unexpected' else full[:9] if scenario=='approve_order_auto' else full
    assert m.events==expected
    saved=scenario in {'approve_order_auto','reward_referrer_if_first_purchase','notify','delivery'}
    assert len(rows(m))==(2 if saved else 0)
    assert len(m.remote)==(2 if saved or scenario=='add_custom_config' else 1 if scenario in {'rollback','unexpected'} else 0)
    with m.db._get_conn() as c:s=c.execute('SELECT status FROM orders WHERE id=?',(m.oid,)).fetchone()[0]
    assert s==('processing' if scenario in {'factory','unexpected','approve_order_auto','lost_claim','release_order_claim'} else 'approved' if saved or scenario in {'add_custom_config','prior'} else 'pending')
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==(23400 if scenario in {'add_custom_config','notify','delivery'} else 0)
    assert len(m.background)==int(scenario=='delivery') and all(type(e) is RuntimeError and str(e)=='synthetic paid stock fault' for e in m.background)
    if scenario in short and not fatal:assert [p['chat_id'] for _,p in m.messages]==[9001,9002] and all('ساخت خودکار' in p['text'] for _,p in m.messages)
    elif scenario in {'add_custom_config','notify','delivery'}:assert [p['chat_id'] for _,p in m.messages]==[BUYER]
    else:assert not m.messages
    assert m.get_invoice(m.iid)['status']=='completed'
    repeat(m)
