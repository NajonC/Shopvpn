"""R13: selected request alone, authentic producer payload, real dedicated caller."""
import asyncio
from types import SimpleNamespace
import pytest
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_dedicated_fulfillment import dedicated, dedicated_positive, TOKEN, USERNAME
from tests.integration.test_composite_ai_catalog_legacy import dump

@pytest.mark.parametrize('marker',['request','legacy',None,'unrelated'])
def test_dedicated_request(initial_supply,dedicated,monkeypatch,marker):
    c=dedicated
    req=produced(c)
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE products SET service_kind='legacy'")
        if marker=='unrelated':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.decoy,))
        conn.execute('UPDATE reseller_requests SET status=?,user_id=6102,owner_telegram_id=?,bot_choice=?,wants_miniapp=1,wants_web_panel=1,wants_custom_config=1,service_kind=? WHERE id=?',('awaiting_bot_info',OWNER,'dedicated','composite' if marker=='request' else 'legacy' if marker=='legacy' else None,req['id']))
    c.db.set_reseller_request_bot(req['id'],TOKEN,USERNAME)
    req=dict(c.db.get_reseller_request(req['id']))
    assert c.web._decode_reseller_supply_items(req['request_text'])==[]
    c.effects.clear();c.events.clear();c.messages.clear()
    async def notice(uid,text,**kw):c.messages.append((uid,text,c.state()))
    c.bot=SimpleNamespace(send_message=notice)
    real_claim=c.db.claim_reseller_request_finalization
    def claim(rid):
        assert rid==req['id'], 'exact dedicated selected request at first claim'
        return real_claim(rid)
    monkeypatch.setattr(c.db,'claim_reseller_request_finalization',claim)
    before=dump(c.db);fsm=c.fsm()
    result=asyncio.run(c.finalize(req,c.bot,SimpleNamespace()))
    if marker=='request':
        assert c.effects==[] and dump(c.db)==before, 'composite dedicated request reached provisioning claim'
        assert not c.path.parent.exists() and c.fsm()==fsm, 'composite dedicated request changed files/FSM'
        assert result is None and len(c.messages)==1 and c.messages[0][:2]==(6102,'composite_unsupported'), 'explicit dedicated request composite refusal'
        assert c.messages[0][2]==c.state()
        return
    assert result is None and c.effects, 'ordinary dedicated request permitted'
    reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req['id']}"
    credit=[(OWNER,req['supply_product_id'],req['supply_qty'])]
    done=next(e for e in c.effects if e[0]=='complete_reseller_request')
    assert done[3][:2]==(credit,[(OWNER,0,reason,req['reviewed_by'])]), 'dedicated selected credit/log persisted before completion'
    assert all(m[2][0]==credit and m[2][2]==[(req['id'],'completed')] for m in c.messages), 'dedicated selected notices observe completed row'
    dedicated_positive(c,req)
