"""Unaccepted C12 investigation, NOT a replacement for its acceptance tests."""
import asyncio
import inspect
import json
import os
from pathlib import Path
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests._harness.legacy_bot import find_handler
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, stored, project, OWNER, ADMIN

@pytest.mark.parametrize('shape',['single','first','list'])
def test_actual_dedicated_compact_allocation(fulfillment,monkeypatch,shape):
    c=fulfillment
    monkeypatch.setattr(handlers_user,'RESELLER_DBS_DIR',str(c.tmp/'dedicated'))
    assert not (c.tmp/'dedicated').exists()
    # Exact compact payload shape emitted at admin_panel/server.py:4687.
    req=stored(c,shape,interface=True)
    token='123456789:'+'S'*35  # Synthetic only; never printed/stored in evidence.
    c.db.set_reseller_request_status(req['id'],'awaiting_bot_info',owner_telegram_id=OWNER,
                                    bot_choice='dedicated',wants_custom_config=1)
    c.db.set_reseller_request_bot(req['id'],token,'synthetic_dedicated_bot')
    req=dict(c.db.get_reseller_request(req['id']))
    project(c,monkeypatch,'legacy')
    starts=[]
    async def start(*args,**kw):
        # Record no token in evidence. Assert exact stored value at transport seam.
        assert args==(token,str(c.tmp/'dedicated'/'synthetic_dedicated_bot.db'),OWNER)
        assert kw=={'is_main_bot':False}
        starts.append({'owner':args[2],'is_main_bot':kw['is_main_bot']})
        return True
    claim=c.db.claim_reseller_request_finalization
    claims=[]
    def claimed(rid):
        result=claim(rid)
        claims.append([rid,result,c.db.get_reseller_request(rid)['status']])
        return result
    monkeypatch.setattr(c.db,'claim_reseller_request_finalization',claimed)
    router=handlers_user.create_user_router(c.db,is_main_bot=True,bot_manager=SimpleNamespace(start_bot=start))
    helper=inspect.getclosurevars(find_handler(router,'callback_query','reseller_request_owner_id_confirmed')).nonlocals['_finalize_dedicated_bot_reseller']
    asyncio.run(helper(req,c.bot,SimpleNamespace()))
    expected=sorted([(OWNER,c.p,4)] if shape=='single' else [(OWNER,c.p,4),(OWNER,c.sibling,2)])
    actual=c.state()[0]
    assert claims==[[req['id'],True,'provisioning']]
    assert starts==[{'owner':OWNER,'is_main_bot':False}]
    assert c.db.get_reseller_request(req['id'])['status']=='completed'
    reg=c.db.get_reseller_bot_by_token(token)
    assert reg['owner_telegram_id']==OWNER and reg['bot_username']=='synthetic_dedicated_bot'
    path=c.tmp/'dedicated'/'synthetic_dedicated_bot.db'
    assert path.is_file()
    from database import Database
    tenant=Database(str(path))
    assert tenant.get_setting('miniapp_tenant_id')==str(reg['id'])
    assert tenant.get_setting('custom_config_enabled')=='1'
    tenant.close()
    assert c.db.get_reseller_panel(OWNER)['id']==c.panel
    reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req['id']}"
    assert c.state()[1]==[(OWNER,0,reason,ADMIN)]*len(actual)
    assert [m[0] for m in c.messages]==[OWNER,9001]
    assert all(m[2][0]==actual and m[2][2]==[(req['id'],'completed')] for m in c.messages)
    snapshot={'shape':shape,'payload':req['request_text'],'expected_credit':expected,'actual_credit':actual,
              'claim':claims,'request_status':'completed','registered':True,'tenant_settings_checked':True,
              'panel':c.panel,'log_count':len(c.state()[1]),'recipients':[m[0] for m in c.messages],
              'effect_names':[e[0] for e in c.effects]}
    Path(os.environ['B04_DIAGNOSTICS'],shape+'.json').write_text(json.dumps(snapshot,indent=2)+'\n')
    assert actual==expected, 'C12 actual compact list omitted selected allocation before successful completion'
