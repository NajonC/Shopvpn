"""T050gz/ha independent signed Plisio AUTO credit/mirror/effects and faults."""
from pathlib import Path
import pytest
import database
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import reseller_auto_provision as auto
import panel_providers
from fastapi import HTTPException
from tests.integration.test_composite_miniapp_plisio_direct import mini,prepare as direct_prepare,rows,state,repeat,LINK,BUYER,REF,MAIN_TOKEN
from tests.integration.test_composite_miniapp_plisio_inline_stock import invoke
from tests.integration.test_composite_ai_catalog_legacy import dump
OWNER=9001

@pytest.fixture
def auto_mini(mini,tmp_path):
    mini.supply=database.Database(str(tmp_path/'supply.db'));mini.supply.init_db(OWNER)
    try:yield mini
    finally:mini.supply.close()


def prepare(m,mp,representation='dict',kind=None,marker='product',quantity=2,days=17,model='volume_credit',scenario='success'):
    direct_prepare(m,mp,representation,kind,marker,quantity,days,10,scenario)
    with m.db._get_conn() as c:c.execute('UPDATE products SET provision_server_id=NULL WHERE id=?',(m.pid,))
    # Occupy local id2 so a raw main-server id cannot masquerade as a mirror.
    m.db.add_panel_server('Local unrelated','3xui','https://local.example.invalid','synthetic','synthetic')
    db=m.supply;db.add_or_update_user(OWNER,'owner','Owner');db.set_reseller_status(OWNER,True)
    cat=db.add_category('Supply');pid=db.add_product(cat,'Supply',999);assert pid==m.pid
    db.add_panel_server('Unused','3xui','https://unused.example.invalid','synthetic','synthetic')
    m.sid=db.add_panel_server('Supply','3xui','https://supply.example.invalid','synthetic','synthetic')
    db.set_reseller_panel(OWNER,m.sid);db.set_reseller_supply_model(OWNER,model,pid)
    db.adjust_reseller_credit(OWNER,100);db.set_reseller_product_credit(OWNER,pid,10)
    mp.setattr(auto,'MAIN_DB_PATH',db.db_path)
    users=iter(['r1','r2','r3','r4','r5','r6']);mp.setattr(auto,'_random_username',lambda prefix:next(users))
    if scenario in {'inactive','release_order_claim','list_admins','admin_first','admin_all'}:
        with db._get_conn() as c:c.execute('UPDATE panel_servers SET is_active=0 WHERE id=?',(m.sid,))
    if scenario=='disabled':db.set_reseller_status(OWNER,False)
    if scenario=='shortage':
        if model=='fixed_product':db.set_reseller_product_credit(OWNER,pid,1)
        else:db.adjust_reseller_credit(OWNER,-99)
    old=m.db.get_or_create_mirror_panel_server
    def mirror(server,_old=old):
        m.events.append('mirror');assert server['id']==m.sid
        if m.fault=='mirror':raise RuntimeError('synthetic mirror fault')
        return _old(server)
    mp.setattr(m.db,'get_or_create_mirror_panel_server',mirror)
    for name in ['consume_reseller_credit','consume_reseller_product_credit']:
        old=getattr(database.Database,name)
        def consume(db,*a,_old=old,_name=name,**kw):
            assert db.db_path==m.supply.db_path;m.events.append(_name);m.args.append((_name,a,kw))
            if m.fault=='race':
                with db._get_conn() as c:
                    if _name=='consume_reseller_credit':c.execute('UPDATE users SET reseller_credit_gb=1 WHERE telegram_id=?',(OWNER,))
                    else:c.execute('UPDATE reseller_product_credit SET qty_remaining=1 WHERE reseller_id=?',(OWNER,))
            return _old(db,*a,**kw)
        mp.setattr(database.Database,name,consume)
    m.model=model;m.events.clear();m.fault=None


def balance(m):return m.supply.get_reseller_credit(OWNER),m.supply.get_reseller_product_credit(OWNER,m.pid)
def retry(m):
    supply=dump(m.supply);repeat(m);assert dump(m.supply)==supply


@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',['order','product'])
@pytest.mark.parametrize('prior',[False,True])
def test_composite_auto_before_log_credit_remote(auto_mini,monkeypatch,representation,marker,prior):
    m=auto_mini;prepare(m,monkeypatch,representation,'composite',marker,scenario='prior' if prior else 'success');before=(dump(m.db),dump(m.supply))
    for _ in range(2):
        invoke(m)
        assert not m.events and (dump(m.db),dump(m.supply))==before and not m.remote and not m.messages and not m.delivery and not m.photos,'missing T053 independent Plisio AUTO admission'
        assert isinstance(m.error,HTTPException) and m.error.status_code==403 and 'composite' in m.error.detail.lower(),'missing T053 explicit AUTO refusal'
        assert all(x not in m.error.detail for x in [LINK,'synthetic','r1']) and not m.background


MODES=[('dict','volume_credit'),('sqlite','volume_credit'),('dict','fixed_product')]
@pytest.mark.parametrize('representation,model',MODES)
@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('quantity,days',[(0,0),(2,17),(2,None)])
def test_auto_credit_mirror_effects_delivery_repeat(auto_mini,monkeypatch,representation,model,kind,quantity,days):
    m=auto_mini;prepare(m,monkeypatch,representation,kind,quantity=quantity,days=days,model=model)
    assert invoke(m)=={'status':'ok'} and m.error is None and not m.background
    q=quantity or 1;d=30 if days is None else days;users=['r'+str(i) for i in range(1,q+1)];consume='consume_reseller_product_credit' if model=='fixed_product' else 'consume_reseller_credit'
    assert m.events==['log_webhook_event','update_crypto_invoice_status','claim_order','factory']+['create']*q+[consume,'mirror']+['add_custom_config']*q+['approve_order_auto','reward_referrer_if_first_purchase']
    assert m.calls==[('create',u,10,d) for u in users] and m.remote=={u:(10,d) for u in users}
    event=next(x for x in m.args if x[0]==consume)
    assert event==((consume,(OWNER,m.pid,q),{}) if model=='fixed_product' else (consume,(OWNER,q*10),dict(reason=f'خرید خودکار مشتری - محصول «Mini Stock» × {q}')))
    assert balance(m)==((100,10-q) if model=='fixed_product' else (100-q*10,10))
    assert len(rows(m))==q
    for r,u in zip(sorted(rows(m),key=lambda x:x['id']),users):
        mirror=m.db.get_panel_server(r['panel_server_id'])
        assert mirror['is_mirror']==1 and mirror['mirror_source_id']==m.sid and mirror['api_url']=='https://supply.example.invalid' and r['panel_server_id']!=m.sid
        assert {k:r[k] for k in ['username','user_id','order_id','volume_gb','duration_days','subscription_url','source','product_id']}==dict(username=u,user_id=BUYER,order_id=m.oid,volume_gb=10,duration_days=d,subscription_url=LINK+u,source='direct_product',product_id=None)
        assert (r['expires_at'] is None)==(d==0)
        assert [(h['event_type'],h['detail']) for h in m.db.get_custom_config_history(r['id'])]==[('purchase',f'10 گیگ / {d} روز')]
    if model=='volume_credit':
        log=m.supply.get_reseller_credit_log(OWNER)[0];assert log['delta_gb']==-q*10 and log['reason']==f'خرید خودکار مشتری - محصول «Mini Stock» × {q}'
    assert m.db.get_order(m.oid)['status']=='approved' and m.get_invoice(m.iid)['status']=='completed'
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==23400 and m.db.get_user(BUYER)['referral_first_purchase_rewarded']==1
    assert m.messages==[(f'https://api.telegram.org/bot{MAIN_TOKEN}/sendMessage',dict(chat_id=BUYER,text='✅ پرداخت کریپتو تایید شد!\n📦 محصول: Mini Stock'))]
    assert [text for _,_,text in m.delivery if 'لینک اشتراک شما' in text]==[f'🔗 لینک اشتراک شما (برای کپی):\n`{LINK+u}`' for u in users]
    assert len(m.photos)==q and all(t==MAIN_TOKEN and uid==BUYER and data.startswith(b'\x89PNG') for t,uid,data,_,_ in m.photos)
    assert all(t==MAIN_TOKEN and uid==BUYER for t,uid,_ in m.delivery)
    assert m.delivery[-1][2]=='💰 مبلغ کل پرداخت\u200cشده: 180,000 تومان'+(f' ({q} عدد کانفیگ)' if q>1 else '')
    retry(m)


@pytest.mark.parametrize('representation,model',MODES)
@pytest.mark.parametrize('scenario',['disabled','shortage','inactive','factory','create','second','rollback','unexpected','race','mirror','add_custom_config','approve_order_auto','reward_referrer_if_first_purchase','notify','delivery','lost_claim','prior','release_order_claim','list_admins','admin_first','admin_all'])
def test_auto_fault_credit_persistence_fresh_retry(auto_mini,monkeypatch,representation,model,scenario):
    m=auto_mini;prepare(m,monkeypatch,representation,model=model,scenario=scenario);m.fault=scenario;before=balance(m)
    result=invoke(m);fatal=scenario in {'factory','unexpected','approve_order_auto','reward_referrer_if_first_purchase','release_order_claim','list_admins'}
    assert result==(None if fatal else {'status':'ok'})
    assert (type(m.error),str(m.error))==((panel_providers.PanelError,'synthetic panel fault') if scenario=='factory' else (RuntimeError,'synthetic panel fault') if scenario=='unexpected' else (RuntimeError,'synthetic inline fault') if fatal else (type(None),'None'))
    base=['log_webhook_event','update_crypto_invoice_status'];consume='consume_reseller_product_credit' if model=='fixed_product' else 'consume_reseller_credit';full=base+['claim_order','factory','create','create',consume,'mirror','add_custom_config','add_custom_config','approve_order_auto','reward_referrer_if_first_purchase']
    short={k:base+['claim_order'] for k in ['disabled','shortage','inactive','release_order_claim','list_admins','admin_first','admin_all']};short.update(create=full[:5],second=full[:6]+['delete'],rollback=full[:6]+['delete'],race=full[:7]+['delete','delete'])
    expected=short[scenario]+['release_order_claim']+([] if scenario=='release_order_claim' else ['list_admins']) if scenario in short else base if scenario=='prior' else full[:3] if scenario=='lost_claim' else full[:4] if scenario=='factory' else full[:6] if scenario=='unexpected' else full[:8]+full[10:] if scenario=='mirror' else full[:11] if scenario=='approve_order_auto' else full
    assert m.events==expected
    consumed=scenario in {'mirror','add_custom_config','approve_order_auto','reward_referrer_if_first_purchase','notify','delivery'}
    expected_balance=((100,8) if model=='fixed_product' else (80,10)) if consumed else ((100,1) if model=='fixed_product' else (1,10)) if scenario=='race' else before
    assert balance(m)==expected_balance
    saved=scenario in {'approve_order_auto','reward_referrer_if_first_purchase','notify','delivery'}
    assert len(rows(m))==(2 if saved else 0)
    assert len(m.remote)==(2 if consumed else 1 if scenario in {'rollback','unexpected'} else 0)
    with m.db._get_conn() as c:s=c.execute('SELECT status FROM orders WHERE id=?',(m.oid,)).fetchone()[0]
    assert s==('processing' if scenario in {'factory','unexpected','approve_order_auto','lost_claim','release_order_claim'} else 'approved' if consumed or scenario=='prior' else 'pending')
    assert m.db.get_wallet_credit(BUYER)==777 and m.db.get_wallet_credit(REF)==(23400 if scenario in {'mirror','add_custom_config','notify','delivery'} else 0)
    assert len(m.background)==int(scenario=='delivery') and all(type(e) is RuntimeError and str(e)=='synthetic paid stock fault' for e in m.background)
    if scenario in short and not fatal:assert [p['chat_id'] for _,p in m.messages]==[9001,9002] and all('ساخت خودکار' in p['text'] for _,p in m.messages)
    elif scenario in {'mirror','add_custom_config','notify','delivery'}:assert [p['chat_id'] for _,p in m.messages]==[BUYER]
    else:assert not m.messages
    assert m.get_invoice(m.iid)['status']=='completed';retry(m)


def test_auto_sqlite_fixed_legacy_get_failure(auto_mini,monkeypatch):
    m=auto_mini;prepare(m,monkeypatch,'sqlite',model='fixed_product');before=balance(m)
    assert invoke(m) is None and type(m.error) is AttributeError and "has no attribute 'get'" in str(m.error)
    assert m.events==['log_webhook_event','update_crypto_invoice_status','claim_order'] and not rows(m) and not m.remote and balance(m)==before
    retry(m)
