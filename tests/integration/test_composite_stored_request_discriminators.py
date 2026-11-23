"""R11/R12 independent stored request and compact later-product discriminators."""
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER, ADMIN, run, positive
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_ai_catalog_legacy import dump


@pytest.mark.parametrize('entry,marker',[
    ('web','request'),('telegram','request'),('telegram','later'),
    ('web','legacy'),('telegram','legacy'),('web',None),('telegram',None),
    ('web','unrelated'),('telegram','unrelated')])
def test_stored_discriminators(initial_supply,monkeypatch,entry,marker):
    c=initial_supply
    # Primary ID1, later ID2; authentic producer bytes, no decoder substitution.
    c.p,c.sibling=c.sibling,c.p
    req=produced(c)
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute('UPDATE products SET service_kind=?',('legacy',))
        conn.execute('UPDATE reseller_requests SET bot_choice=?,wants_miniapp=1,owner_telegram_id=6102,service_kind=? WHERE id=?',('none','composite' if marker=='request' else 'legacy' if marker=='legacy' else None,req['id']))
        if marker=='later':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.p,))
        if marker=='unrelated':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.decoy,))
    req=dict(c.db.get_reseller_request(req['id']))
    assert req['supply_product_id']==c.sibling and req['reviewed_by']==ADMIN
    assert c.web._decode_reseller_supply_items(req['request_text'])==[], 'approved compact decoder characterization retained'
    c.effects.clear();c.events.clear();c.messages.clear()
    async def notice(uid,text,**kw):c.messages.append((uid,text,c.state()))
    monkeypatch.setattr(c.web,'notify_user',notice);c.bot=SimpleNamespace(send_message=notice)
    before=dump(c.db);outcome=run(c,entry,req)
    if marker in ('request','later'):
        assert c.effects==[] and dump(c.db)==before, 'composite stored discriminator reached registration/settings/credit/completion'
        assert not (c.tmp/'tenants').exists(), 'composite stored discriminator created tenant files'
        if entry=='web':
            assert outcome==(403,'composite_unsupported') and c.messages==[], 'explicit web stored request composite refusal'
        else:
            assert outcome is None and len(c.messages)==1 and c.messages[0][:2]==(OWNER,'composite_unsupported'), 'explicit Telegram stored discriminator refusal to selected requester'
            assert c.messages[0][2]==c.state()
        return
    assert outcome is None and c.effects, 'ordinary stored discriminator permitted'
    names=[e[0] for e in c.effects]
    def event(name):
        found=[e for e in c.effects if e[0]==name]
        assert len(found)==1, 'exact stored effect count '+name
        return found[0]
    registry=event('register_reseller_bot')
    assert registry[1:3]==((f"no-bot:{req['id']}:{OWNER}",f"noBot_{req['id']}_{OWNER}",OWNER,'Stored owner (@synthetic)',str(c.tmp/'tenants'/f"noBot_{req['id']}_{OWNER}.db")),{'has_live_bot':0}), 'exact stored registration owner arguments'
    assert event('set_reseller_miniapp_enabled')[1:3]==((1,True),{}), 'exact stored interface setting'
    assert event('set_reseller_status')[1:3]==((OWNER,True),{}), 'exact stored selected owner status'
    assert event('set_reseller_supply_model')[1:3]==((OWNER,'fixed_product',c.sibling),{}), 'exact stored selected owner model'
    reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req['id']}"+(' (پنل وب)' if entry=='web' else '')
    assert event('set_reseller_product_credit')[1:3]==((OWNER,c.sibling,2),{'admin_id':ADMIN,'reason':reason}), 'exact stored primary grant owner product quantity reviewer reason'
    assert event('set_reseller_panel')[1:3]==((OWNER,c.panel),{}), 'exact stored selected owner panel'
    done=event('complete_reseller_request')
    assert done[1:3]==((req['id'],OWNER),{}), 'exact stored completion request and owner'
    assert done[3][:2]==([(OWNER,c.sibling,2)],[(OWNER,0,reason,ADMIN)]), 'stored credit and log persist before completion'
    assert [m[0] for m in c.messages]==[OWNER,9001], 'exact stored requester and admin recipients'
    assert all(m[2]==([(OWNER,c.sibling,2)],[(OWNER,0,reason,ADMIN)],[(req['id'],'completed')]) for m in c.messages), 'stored completion precedes requester and admin publication'
    assert names==['register_reseller_bot','set_reseller_miniapp_enabled','set_reseller_status','set_reseller_supply_model','set_reseller_product_credit','set_reseller_panel','complete_reseller_request'], 'exact stored fulfillment effect order'
    positive(c,entry,req,[(c.sibling,2)],interface=True)
    assert c.db.get_reseller_product_credit(OWNER,c.p)==0 and len(c.state()[1])==1, 'compact primary-only no second allocation/log retained'
    assert c.db.get_reseller_request(req['id'])['owner_telegram_id']==OWNER, 'completion selected requester rather than stored foreign owner'
