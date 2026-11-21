"""B01/P04 C05+C09: actual stored no-bot callers, real SQL, synthetic transport."""
import asyncio
import inspect
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import handlers_admin
from tests._harness.legacy_bot import find_handler
from tests._harness.legacy_web import load_admin_panel, session_cookie
from tests.integration.test_composite_ai_catalog_legacy import dump

OWNER=6101
ADMIN=2

@pytest.fixture
def fulfillment(tmp_path, monkeypatch):
    db=database.Database(str(tmp_path/'main.db'));db.init_db(9001)
    for uid in (OWNER,6102):db.add_or_update_user(uid,'synthetic','Stored owner')
    db.create_web_admin('decoy','synthetic-hash',role='owner')
    assert db.create_web_admin('owner','synthetic-hash',role='owner')==ADMIN
    cat=db.add_category('Supply')
    p=db.add_product(cat,'Selected',1000,is_auto_provision=True)
    sibling=db.add_product(cat,'Sibling',2000,is_auto_provision=True)
    decoy=db.add_product(cat,'Unrelated',3000,is_auto_provision=True)
    panel=db.add_panel_server('Synthetic','marzban','https://panel.invalid','synthetic','synthetic')
    db.update_panel_server(panel,used_for_reseller=1)
    web=load_admin_panel(tmp_path);monkeypatch.setattr(web.MAIN_TENANT,'db',db)
    for mod in (web,handlers_admin):monkeypatch.setattr(mod,'RESELLER_DBS_DIR',str(tmp_path/'tenants'))
    router=handlers_admin.create_admin_router(db,is_main_bot=True)
    helper=inspect.getclosurevars(find_handler(router,'callback_query','cb_resreq_payok')).nonlocals['_finalize_no_bot_reseller_request']
    c=SimpleNamespace(db=db,web=web,tg=helper,p=p,sibling=sibling,decoy=decoy,panel=panel,effects=[],messages=[],tmp=tmp_path)
    def state():
        with db._get_conn() as conn:
            return ([tuple(r) for r in conn.execute('SELECT reseller_id,product_id,qty_remaining FROM reseller_product_credit ORDER BY reseller_id,product_id')],
                    [tuple(r) for r in conn.execute('SELECT user_id,delta_gb,reason,admin_id FROM reseller_credit_log ORDER BY id')],
                    [tuple(r) for r in conn.execute('SELECT id,status FROM reseller_requests ORDER BY id')])
    c.state=state
    for name in ('register_reseller_bot','enable_reseller_web_panel','set_reseller_miniapp_enabled','set_reseller_status','set_reseller_supply_model','set_reseller_product_credit','adjust_reseller_credit','set_reseller_panel','complete_reseller_request','enable_inline_reseller'):
        real=getattr(db,name)
        def observe(*args,_name=name,_real=real,**kw):
            c.effects.append((_name,args,kw,state()))
            return _real(*args,**kw)
        monkeypatch.setattr(db,name,observe)
    async def notice(uid,text,**kw):c.messages.append((uid,text,state()))
    async def me(*args):return {'username':'synthetic_bot'}
    monkeypatch.setattr(web,'notify_user',notice);monkeypatch.setattr(web,'tg_get_me',me)
    c.bot=SimpleNamespace(send_message=notice)
    yield c
    db.close()


def stored(c,shape,interface=False,inline=False,volume=False):
    text='Synthetic stored request'
    if shape in ('list','first'):text+=' [[RESSELLER_SUPPLY_ITEMS:'+json.dumps(([{'product_id':c.sibling,'quantity':2},{'product_id':c.p,'quantity':4}] if shape=='list' else [{'product_id':c.p,'quantity':4},{'product_id':c.sibling,'quantity':2}]),separators=(',',':'))+']]'
    rid=c.db.create_reseller_request(OWNER,12 if volume else 0,text,0,'volume_credit' if volume else 'fixed_product',None if volume else c.sibling if shape=='list' else c.p,None if volume else 2 if shape=='list' else 4,bot_choice='inline_link' if inline else 'none',wants_miniapp=int(interface))
    c.db.set_reseller_request_status(rid,'awaiting_bot_info',reviewed_by=ADMIN,panel_server_id=c.panel)
    return dict(c.db.get_reseller_request(rid))


def project(c,monkeypatch,marker):
    real=c.db.get_product
    def selected(pid):
        row=real(pid)
        if row is None:return None
        row=dict(row);row.pop('service_kind',None)
        if pid==c.p and marker in ('legacy','composite'):row['service_kind']=marker
        if pid==c.decoy and marker=='unrelated':row['service_kind']='composite'
        return row
    monkeypatch.setattr(c.db,'get_product',selected)


def run(c,entry,req):
    async def scenario():
        try:
            if entry=='web':await c.web._finalize_no_bot_reseller_request_web(req)
            else:await c.tg(req,c.bot)
            return None
        except HTTPException as exc:return (exc.status_code,exc.detail)
    return asyncio.run(scenario())


@pytest.mark.parametrize('entry',['web','telegram'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_stored_no_bot_admission(fulfillment,monkeypatch,entry,marker):
    c=fulfillment;req=stored(c,'single',interface=True);project(c,monkeypatch,marker)
    before=dump(c.db);outcome=run(c,entry,req)
    if marker=='composite':
        assert c.effects==[], 'composite no-bot caller invoked registration/settings/grant/completion'
        assert dump(c.db)==before, 'composite no-bot caller changed SQL'
        assert not (c.tmp/'tenants').exists(), 'composite no-bot caller created tenant files'
        if entry=='web':assert outcome==(403,'composite_unsupported') and c.messages==[]
        else:assert len(c.messages)==1 and c.messages[0][0]==OWNER and 'composite' in c.messages[0][1].lower()
        return
    assert outcome is None
    positive(c,entry,req,[(c.p,4)],interface=True)


def positive(c,entry,req,items,interface=False,volume=False,inline=False):
    reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req['id']}"+(' (پنل وب)' if entry=='web' else '')
    names=[e[0] for e in c.effects]
    assert names, 'permitted no-bot request must execute actual fulfillment'
    expected=(['register_reseller_bot','set_reseller_miniapp_enabled'] if interface else [])+['set_reseller_status','set_reseller_supply_model']+(['adjust_reseller_credit'] if volume else ['set_reseller_product_credit']*len(items))+['set_reseller_panel','complete_reseller_request']+(['enable_inline_reseller'] if inline else [])
    assert next(e for e in c.effects if e[0]=='set_reseller_status')[1:3]==((OWNER,True),{})
    assert next(e for e in c.effects if e[0]=='set_reseller_supply_model')[1:3]==((OWNER,req['supply_model'],req['supply_product_id']),{})
    for event,(pid,qty) in zip([e for e in c.effects if e[0]=='set_reseller_product_credit'],items):
        assert event[1:3]==((OWNER,pid,qty),{'admin_id':ADMIN,'reason':reason}), 'exact no-bot grant owner/quantity/reviewer/reason'
    expected_credit=sorted((OWNER,pid,qty) for pid,qty in items)
    done=next(e for e in c.effects if e[0]=='complete_reseller_request')
    assert done[1:3]==((req['id'],OWNER),{})
    assert done[3][0]==expected_credit, 'credit must persist before completion'
    assert done[3][1]==[(OWNER,12 if volume else 0,reason,ADMIN)]* (1 if volume else len(items)), 'credit log must persist before completion'
    assert next(e for e in c.effects if e[0]=='set_reseller_panel')[1:3]==((OWNER,c.panel),{})
    assert names==expected, 'exact no-bot business effect order'
    assert c.state()[0]==expected_credit
    assert c.messages and c.messages[0][0]==OWNER
    assert all(m[2][2]==[(req['id'],'completed')] for m in c.messages), 'messages must observe completed request'
    assert all(m[2][0]==expected_credit for m in c.messages)
    assert [m[0] for m in c.messages]==[OWNER,9001]
    if interface:
        e=c.effects[0]
        assert e[1]==(f"no-bot:{req['id']}:{OWNER}",f"noBot_{req['id']}_{OWNER}",OWNER,'Stored owner (@synthetic)',str(c.tmp/'tenants'/f"noBot_{req['id']}_{OWNER}.db"))
        assert e[2]=={'has_live_bot':0}
        assert c.effects[1][1:3]==((1,True),{})
        tenant=database.Database(e[1][-1])
        assert tenant.get_setting('miniapp_tenant_id')=='1'
        assert tenant.get_setting('custom_config_enabled')=='0'
        tenant.close()
    if volume:
        e=next(e for e in c.effects if e[0]=='adjust_reseller_credit')
        assert e[1:3]==((OWNER,12),{'admin_id':ADMIN,'reason':reason})
    if inline:assert f'https://t.me/synthetic_bot?start=resref_{OWNER}' in c.messages[0][1]


@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite_first','composite_second'])
def test_web_actual_encoded_list(fulfillment,monkeypatch,marker):
    c=fulfillment;req=stored(c,'first' if marker=='composite_first' else 'list')
    composite=isinstance(marker,str) and marker.startswith('composite')
    project(c,monkeypatch,'composite' if composite else marker);before=dump(c.db)
    # Characterize the real decoder defect. Admission must independently inspect
    # the actual compact payload; fulfillment continues executing this decoder.
    assert c.web._decode_reseller_supply_items(req['request_text'])==[]
    outcome=run(c,'web',req)
    if composite:
        assert c.effects==[], 'composite list item escaped web admission before settings/grant'
        assert dump(c.db)==before and c.messages==[]
        assert outcome==(403,'composite_unsupported')
        return
    assert outcome is None
    positive(c,'web',req,[(c.sibling,2)])
    assert c.db.get_reseller_product_credit(OWNER,c.p)==0, 'characterized compact-list fallback must preserve omitted second allocation'


def test_web_inline_legacy(fulfillment,monkeypatch):
    c=fulfillment;req=stored(c,'single',inline=True);project(c,monkeypatch,'legacy')
    assert run(c,'web',req) is None
    positive(c,'web',req,[(c.p,4)],inline=True)


def test_telegram_volume_legacy(fulfillment):
    c=fulfillment;req=stored(c,'single',volume=True)
    assert run(c,'telegram',req) is None
    positive(c,'telegram',req,[],volume=True)


def test_web_registered_approval_reaches_actual_finalizer(fulfillment,monkeypatch):
    c=fulfillment;req=stored(c,'single');project(c,monkeypatch,'legacy')
    c.db.set_reseller_request_status(req['id'],'awaiting_payment_review')
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.web.app,raise_app_exceptions=False),base_url='http://panel.test') as client:
            return await client.post(f"/api/reseller-requests/{req['id']}/approve-payment",headers={'Cookie':'panel_session='+session_cookie(c.web.ADMIN_PANEL_SECRET,ADMIN,'owner','owner')})
    response=asyncio.run(scenario())
    assert response.status_code==200 and response.json()=={'ok':True}
    positive(c,'web',req,[(c.p,4)])
