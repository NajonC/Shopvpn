"""B04 P08/C12; dedicated compact-list primary fallback is an authorized known bug."""
import asyncio
import inspect
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import handlers_user
from tests._harness.legacy_bot import find_handler
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, stored, project, OWNER, ADMIN
from tests.integration.test_composite_ai_catalog_legacy import dump

TOKEN='123456789:'+'S'*35
USERNAME='synthetic_dedicated_bot'

@pytest.fixture
def dedicated(fulfillment,monkeypatch):
    c=fulfillment;c.path=c.tmp/'dedicated'/f'{USERNAME}.db'
    monkeypatch.setattr(handlers_user,'RESELLER_DBS_DIR',str(c.path.parent))
    assert not c.path.parent.exists()
    real=c.db.claim_reseller_request_finalization
    def claim(rid):
        c.effects.append(('claim',(rid,),{},c.state()))
        result=real(rid)
        assert result and c.db.get_reseller_request(rid)['status']=='provisioning'
        return result
    monkeypatch.setattr(c.db,'claim_reseller_request_finalization',claim)
    async def start(*args,**kw):
        c.effects.append(('start',args,kw,c.state()));return True
    c.router=handlers_user.create_user_router(c.db,is_main_bot=True,bot_manager=SimpleNamespace(start_bot=start))
    c.finalize=inspect.getclosurevars(find_handler(c.router,'callback_query','reseller_request_owner_id_confirmed')).nonlocals['_finalize_dedicated_bot_reseller']
    setting=database.Database.set_setting
    def set_setting(db,key,value):
        if db.db_path==str(c.path):c.effects.append(('tenant_setting',(key,value),{},c.state()))
        return setting(db,key,value)
    monkeypatch.setattr(database.Database,'set_setting',set_setting)
    return c


def prepared(c,shape='single',external=False):
    req=stored(c,shape,interface=True)
    c.db.set_reseller_request_status(req['id'],'awaiting_bot_info',owner_telegram_id=OWNER,
        user_id=6102 if external else OWNER,bot_choice='dedicated',wants_custom_config=1,wants_web_panel=1)
    c.db.set_reseller_request_bot(req['id'],TOKEN,USERNAME)
    return dict(c.db.get_reseller_request(req['id']))


def dedicated_positive(c,req):
    # Both diagnosed compact-list orders intentionally retain primary ONLY.
    pid,qty=req['supply_product_id'],req['supply_qty']
    credit=[(OWNER,pid,qty)];reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req['id']}"
    names=[e[0] for e in c.effects]
    assert names==['claim','register_reseller_bot','set_reseller_miniapp_enabled','enable_reseller_web_panel',
                   'start','tenant_setting','tenant_setting','set_reseller_status','set_reseller_supply_model',
                   'set_reseller_product_credit','set_reseller_panel','complete_reseller_request'], 'exact dedicated effect order'
    def event(name):return next(e for e in c.effects if e[0]==name)
    assert event('claim')[1:3]==((req['id'],),{}) and event('claim')[3][2]==[(req['id'],'awaiting_bot_info')]
    reg=event('register_reseller_bot')
    assert reg[1:3]==((TOKEN,USERNAME,OWNER,'Stored owner (@synthetic)',str(c.path)),{}), 'exact dedicated registration'
    assert reg[3][2]==[(req['id'],'provisioning')], 'dedicated registration after actual claim'
    row=c.db.get_reseller_bot_by_token(TOKEN)
    assert (row['bot_username'],row['owner_telegram_id'],row['db_path'],row['has_live_bot'],row['miniapp_enabled'],row['web_panel_enabled'])==(USERNAME,OWNER,str(c.path),1,1,1)
    assert event('set_reseller_miniapp_enabled')[1:3]==((row['id'],True),{})
    assert event('enable_reseller_web_panel')[1:3]==((row['id'],),{})
    assert event('start')[1:3]==((TOKEN,str(c.path),OWNER),{'is_main_bot':False}), 'exact dedicated start tuple'
    assert [e[1] for e in c.effects if e[0]=='tenant_setting']==[('miniapp_tenant_id',str(row['id'])),('custom_config_enabled','1')]
    assert c.path.is_file()
    tenant=database.Database(str(c.path))
    assert tenant.get_setting('miniapp_tenant_id')==str(row['id']) and tenant.get_setting('custom_config_enabled')=='1'
    with tenant._get_conn() as conn:assert conn.execute('SELECT telegram_id FROM admins').fetchone()[0]==OWNER
    tenant.close()
    assert event('set_reseller_status')[1:3]==((OWNER,True),{})
    assert event('set_reseller_supply_model')[1:3]==((OWNER,'fixed_product',req['supply_product_id']),{})
    assert event('set_reseller_product_credit')[1:3]==((OWNER,pid,qty),{'admin_id':ADMIN,'reason':reason}), 'exact dedicated credit actor quantity reason'
    assert event('set_reseller_panel')[1:3]==((OWNER,c.panel),{})
    done=event('complete_reseller_request')
    assert done[1:3]==((req['id'],OWNER),{})
    assert done[3][0]==credit and done[3][1]==[(OWNER,0,reason,ADMIN)], 'dedicated credit/log persisted before completion'
    assert c.state()[0]==credit and c.state()[1]==[(OWNER,0,reason,ADMIN)], 'dedicated primary-only allocation/log known bug'
    omitted=c.sibling if pid==c.p else c.p
    assert c.db.get_reseller_product_credit(OWNER,omitted)==0, 'dedicated known bug missing nonprimary allocation'
    assert c.db.get_reseller_panel(OWNER)['id']==c.panel
    assert c.db.get_reseller_request(req['id'])['status']=='completed'
    expected=[OWNER]+([6102] if req['user_id']!=OWNER else [])+[9001]
    assert [m[0] for m in c.messages]==expected, 'exact dedicated notice recipients'
    assert all(m[2][0]==credit and m[2][2]==[(req['id'],'completed')] for m in c.messages), 'dedicated notices after complete'
    assert USERNAME in c.messages[0][1] and 'روشن شد' in c.messages[0][1]


@pytest.mark.parametrize('shape',['single','first','list'])
@pytest.mark.parametrize('marker',['legacy',None,'unrelated','composite'])
def test_dedicated_stored(dedicated,monkeypatch,shape,marker):
    c=dedicated;req=prepared(c,shape);project(c,monkeypatch,marker);before=dump(c.db)
    asyncio.run(c.finalize(req,c.bot,SimpleNamespace()))
    if marker=='composite':
        assert c.effects==[], 'composite dedicated effect before admission'
        assert dump(c.db)==before and not c.path.parent.exists(), 'composite dedicated SQL/files changed'
        assert len(c.messages)==1 and c.messages[0][0]==req['user_id'] and c.messages[0][1]=='composite_unsupported', 'explicit dedicated composite refusal'
    else:dedicated_positive(c,req)


def test_dedicated_external_requester(dedicated,monkeypatch):
    c=dedicated;req=prepared(c,external=True);project(c,monkeypatch,'legacy')
    asyncio.run(c.finalize(req,c.bot,SimpleNamespace()))
    dedicated_positive(c,req)
