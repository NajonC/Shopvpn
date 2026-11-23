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
    # The request is resumed after an unrelated conversation has begun. Producer
    # state must not pre-satisfy approval's required write-before-notification.
    c.web._set_main_bot_fsm_state(OWNER,'preserved',{'keep':7})
    assert c.fsm()[0][1:] == ('preserved','{"keep": 7}'), 'independent approval starting requester FSM'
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

def accepted_with_history(c,entry,mode,req,sibling,prior_audits):
    actor=ADMIN if entry=='web' else 9001
    events=[e for e in c.events if e[0] in ('claim','log_admin_action','fsm')]
    assert [e[0] for e in events]==['claim','log_admin_action']+(['fsm'] if entry=='web' and mode=='dedicated' else [])
    assert events[0][1:3]==((req['id'],actor),{}), 'exact approval claim target and actor'
    assert events[0][3]['requests'][0]['status']=='awaiting_payment_review'
    audit=events[1]
    assert audit[3]['requests'][0]['status']=='awaiting_bot_info' and audit[3]['requests'][0]['reviewed_by']==actor, 'claim must persist before approval audit'
    detail=f"درخواست #{req['id']} | کاربر {OWNER} | هزینه: 12,000"+(' (پنل وب - owner)' if entry=='web' else '')
    assert audit[1:3]==((actor,'reseller_request_payment_approve',detail),{}), 'exact approval audit actor action request price'
    snap=c.snapshot()
    assert snap['requests'][1]==sibling
    assert snap['audits']==prior_audits+[(actor,'reseller_request_payment_approve',detail,None,None)]
    current=snap['requests'][0]
    assert current['reviewed_by']==actor and current['id']==req['id'] and current['user_id']==OWNER
    assert c.messages and c.messages[0][0]==OWNER, 'approval recipient'
    if mode=='dedicated':
        assert current['status']=='awaiting_bot_info' and c.effects==[] and c.finalizers==[]
        if entry=='web':
            assert events[2][1:3]==((OWNER,'ResellerRequestFlow:waiting_bot_token',{'resreq_request_id':req['id']}),{}), 'exact selected approval FSM arguments'
            fsm=c.messages[0][2]['fsm'][0]
            assert fsm[0:2]==(OWNER,'ResellerRequestFlow:waiting_bot_token') and json.loads(fsm[2])=={'resreq_request_id':req['id']}, 'approval notice must observe persisted requester FSM'
        else:
            state=c.storage.storage[c.tgkey]
            assert state.state=='ResellerRequestFlow:waiting_bot_token' and state.data=={'keep':7,'resreq_request_id':req['id']}, 'exact selected approval FSM state/data'
            recorded=c.messages[0][3][str(c.tgkey)]
            assert recorded==(state.state,state.data), 'approval notice must observe persisted requester FSM'
        assert c.messages[0][2]['audits']==snap['audits'], 'audit must persist before approval notice'
        assert 'توکن' in c.messages[0][1] and len(c.messages)==1
    else:
        assert current['status']=='completed'
        assert c.state()[0]==[(OWNER,req['supply_product_id'],req['supply_qty'])], 'actual downstream finalizer grant'
        assert [e[0] for e in c.effects][-1]=='complete_reseller_request'
        assert all(m[2]['requests'][0]['status']=='completed' for m in c.messages), 'completion before publication'
        if entry=='web':
            assert len(c.finalizers)==1 and c.finalizers[0][0]['reviewed_by']==actor
            assert c.finalizers[0][1]['audits']==snap['audits'], 'audit must persist before actual finalizer'
        else:
            assert next(e for e in c.events if e[0]=='grant')[3]['audits']==snap['audits'], 'audit must persist before actual finalizer'
            assert c.effects[0][3][2][0]==(req['id'],'awaiting_bot_info')
        assert c.snapshot()['fsm']==c.events[0][3]['fsm']

