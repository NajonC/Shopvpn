"""R10: producer bytes through each actual fixed-tier conditional SQL method."""
import asyncio
import json
import sqlite3
import pytest
from starlette.requests import Request
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER, ADMIN
from tests.integration.test_composite_ai_catalog_legacy import dump


def produced(c):
    c.db.update_reseller_tier('gold',is_enabled=1,has_dedicated_bot=1,has_web_panel=0,has_miniapp=0)
    items=[{'product_id':c.sibling,'quantity':2},{'product_id':c.p,'quantity':4}]
    body=c.web.MakeResellerBody(tier_code='gold',panel_server_id=c.panel,note='Synthetic initial',supply_items=items)
    result=asyncio.run(c.web._provision_reseller_tier(OWNER,dict(c.db.get_reseller_tier('gold')),body,Request({'type':'http','headers':[],'scheme':'http','server':('panel.test',80),'path':'/'}),{'id':ADMIN,'username':'owner'},is_change=False))
    req=dict(c.db.get_reseller_request(result['request_id']))
    assert req['request_text']=='Synthetic initial [[RESSELLER_SUPPLY_ITEMS:'+json.dumps(items,separators=(',',':'))+']]'
    assert (req['user_id'],req['tier_code'],req['supply_model'],req['supply_product_id'],req['supply_qty'])==(OWNER,'gold','fixed_product',c.sibling,2)
    return req


@pytest.mark.parametrize('entry',['manual','gateway'])
@pytest.mark.parametrize('marker',['composite','legacy',None,'unrelated'])
def test_selected_request_sql(initial_supply,monkeypatch,entry,marker):
    c=initial_supply;req=produced(c);rid=req['id']
    sibling=c.db.create_reseller_request(6102,0,'Untouched',tier_code='vip')
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
        conn.execute('UPDATE products SET service_kind=? WHERE id=?',(marker if marker!='unrelated' else None,c.p))
        if marker=='unrelated':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.decoy,))
        conn.execute('UPDATE reseller_requests SET status=?,reviewed_by=? WHERE id=?',('awaiting_payment_review' if entry=='manual' else 'awaiting_payment',ADMIN,rid))
    before=dump(c.db);old=dict(c.db.get_reseller_request(sibling));calls=[]
    real=c.db.switch_agent_tier
    def switch(*args,**kw):
        with sqlite3.connect(c.tmp/'main.db') as conn:
            conn.row_factory=sqlite3.Row
            committed=dict(conn.execute('SELECT * FROM reseller_requests WHERE id=?',(rid,)).fetchone())
        calls.append((args,kw,committed))
        assert committed['status']=='awaiting_bot_info', 'selected SQL committed before tier switch'
        return real(*args,**kw)
    monkeypatch.setattr(c.db,'switch_agent_tier',switch)
    def invoke():
        return c.db.approve_reseller_request_payment(rid,9001) if entry=='manual' else c.db.complete_reseller_request_gateway_payment(rid)
    c.effects.clear();c.events.clear();c.messages.clear()
    try:outcome=invoke();reason=''
    except ValueError as exc:outcome=None;reason=str(exc)
    if marker=='composite':
        assert dump(c.db)==before and calls==[], 'composite later selected SQL reached status transition/tier switch'
        assert reason=='composite_unsupported', 'explicit selected SQL composite refusal'
        return
    assert outcome is True, 'ordinary selected SQL permitted'
    selected=dict(c.db.get_reseller_request(rid))
    assert (selected['id'],selected['user_id'],selected['tier_code'],selected['status'],selected['reviewed_by'])==(rid,OWNER,'gold','awaiting_bot_info',9001 if entry=='manual' else ADMIN), 'exact selected SQL status owner tier reviewer'
    assert len(calls)==1 and calls[0][:2]==((OWNER,'gold'),{}), 'exact selected SQL tier switch arguments'
    assert calls[0][2]==selected, 'selected SQL committed before tier switch'
    assert dict(c.db.get_reseller_request(sibling))==old and c.messages==[], 'selected SQL sibling preserved'
    before=dump(c.db);calls.clear()
    assert invoke() is False and dump(c.db)==before and calls==[], 'selected SQL second invocation has no effects'
