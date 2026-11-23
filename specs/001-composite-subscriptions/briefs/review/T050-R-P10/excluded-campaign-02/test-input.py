"""R14/M and R15/LM: independent caller admission before their own SQL claim."""
import pytest
import json
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER, ADMIN
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_payment_approval_callers import approval, enter
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_ai_catalog_legacy import dump

CASES=[('web','none','request'),('telegram','none','request'),('telegram','none','later')]+[(e,m,k) for e in ['web','telegram'] for m in ['dedicated','none'] for k in ['legacy',None,'unrelated']]
@pytest.mark.parametrize('entry,mode,marker',CASES)
def test_approval_selectors(approval,monkeypatch,entry,mode,marker):
    c=approval;req=produced(c)
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE products SET service_kind='legacy'")
        if marker=='later':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.p,))
        if marker=='unrelated':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.decoy,))
        conn.execute('UPDATE reseller_requests SET status=?,tier_code=NULL,reviewed_by=NULL,bot_choice=?,price_toman=12000,service_kind=? WHERE id=?',('awaiting_payment_review',mode,'composite' if marker=='request' else 'legacy' if marker=='legacy' else None,req['id']))
    sibling=c.db.create_reseller_request(6102,0,'Untouched',0,'fixed_product',c.sibling,2,bot_choice='dedicated')
    c.db.set_reseller_request_status(sibling,'awaiting_payment_review')
    sibling=dict(c.db.get_reseller_request(sibling));req=dict(c.db.get_reseller_request(req['id']))
    assert req['supply_product_id']==c.sibling and c.web._decode_reseller_supply_items(req['request_text'])==[]
    c.events.clear();c.effects.clear();c.messages.clear();c.finalizers.clear()
    before=dump(c.db);snap=c.snapshot();prior_audits=snap['audits']
    response=enter(c,entry,req['id'])
    if marker in ('request','later'):
        assert c.events==[] and c.effects==[], 'composite approval selector reached own payment claim'
        assert dump(c.db)==before and c.snapshot()==snap and not c.finalizers and not c.messages, 'composite approval selector changed SQL/FSM/finalizer/publication'
        if entry=='web':
            assert response.status_code==403 and response.json()['detail']=='composite_unsupported', 'explicit web approval selector composite refusal'
        else:
            state=c.storage.storage[c.tgkey]
            assert state.state=='preserved' and state.data=={'keep':7}
            assert any(e.kind=='callback_answer' and e.show_alert and e.text=='composite_unsupported' for e in c.log.events), 'explicit Telegram approval selector composite refusal'
        return
    if entry=='web':assert response.status_code==200 and response.json()=={'ok':True}, 'ordinary web approval selector permitted'
    assert c.events and c.events[0][0]=='claim', 'ordinary approval selector permitted'
    # Snapshot checks precede inherited call-order assertions: same-count reorders
    # must be detected by actual committed SQL/FSM at the publication boundary.
    audit=next(e for e in c.events if e[0]=='log_admin_action')
    assert audit[3]['requests'][0]['status']=='awaiting_bot_info' and audit[3]['requests'][0]['reviewed_by']==(ADMIN if entry=='web' else 9001), 'selected approval claim persisted before audit'
    if mode=='none':
        if entry=='web':boundary=c.finalizers[0][1]
        else:boundary=next(e for e in c.events if e[0]=='grant')[3]
        assert boundary['audits']==c.snapshot()['audits'] and len(boundary['audits'])==len(prior_audits)+1, 'selected approval audit persisted before real finalizer'
    else:
        assert c.messages[0][2]['audits']==c.snapshot()['audits'] and len(c.messages[0][2]['audits'])==len(prior_audits)+1, 'selected approval audit persisted before notice'
    accepted_with_history(c,entry,mode,req,sibling,prior_audits)
    if mode=='none':assert c.db.get_reseller_product_credit(OWNER,c.p)==0 and len(c.state()[1])==1, 'approval compact primary-only allocation/log preserved'


# Preserve the accepted argument/state/recipient oracle with real producer history.

