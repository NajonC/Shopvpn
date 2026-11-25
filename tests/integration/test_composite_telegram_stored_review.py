"""R18/R19: independent stored LM selectors at registered Telegram review entries."""
import asyncio
import json
import pytest
from tests.integration.test_composite_telegram_review_quote import review,enter
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,OWNER
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_ai_catalog_legacy import dump

@pytest.mark.parametrize('entry',['approve','panel','price','toggle','confirm'])
@pytest.mark.parametrize('marker',['request','later','legacy',None,'unrelated'])
def test_stored_review_boundary(review,monkeypatch,entry,marker):
    c=review;c.db.update_reseller_tier('gold',is_enabled=1)
    c.db.set_setting('card_to_card_enabled','1')
    methods=[m for m in c.db.get_payment_methods_catalog(True) if m['key']!='wallet'];assert methods
    method=methods[0]['key']
    # Two valid choices make toggle removal observable and leave confirmation valid.
    c.db.set_reseller_payment_methods('gold',[method])
    req=produced(c)
    with c.db._get_conn() as conn:
        conn.execute('UPDATE reseller_requests SET tier_code=?,status=?,claimed_by=?,reviewed_by=NULL WHERE id=?',('gold','pending_review',None if entry=='approve' else 9001,req['id']))
    sibling=c.db.create_reseller_request(6102,0,'sibling',0,'fixed_product',c.sibling,2)
    data={'keep':7,'resreq_request_id':req['id'],'resreq_panel_id':c.panel}
    if entry in ('panel','approve'):data={'keep':7}
    state='preserved' if entry in ('panel','approve') else 'AdminResellerRequestFlow:waiting_price'
    if entry in ('toggle','confirm'):
        data.update(resreq_price=12000,resreq_pm_items=[[m['key'],m['label']] for m in methods],resreq_pm_selected=[method]);state='AdminResellerRequestFlow:waiting_payment_methods'
    async def seed():
        await c.context.set_state(state);await c.context.set_data(data)
    asyncio.run(seed())
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE products SET service_kind='legacy'")
        if marker=='later':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.p,))
        if marker=='unrelated':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.decoy,))
        conn.execute('UPDATE reseller_requests SET service_kind=? WHERE id=?',('composite' if marker=='request' else 'legacy' if marker=='legacy' else None,req['id']))
    req=dict(c.db.get_reseller_request(req['id']))
    assert req['supply_product_id']==c.sibling and c.web._decode_reseller_supply_items(req['request_text'])==[]
    prior_audits=c.snapshot()['audits'];sql_before=dump(c.db)
    before=c.snapshot();fsm=c.reviewstate();c.events.clear();c.effects.clear();c.messages.clear()
    audit_states=[];real_audit=c.db.log_admin_action
    def observe_audit(*args,**kw):
        audit_states.append(c.reviewstate());return real_audit(*args,**kw)
    monkeypatch.setattr(c.db,'log_admin_action',observe_audit)
    enter(c,entry,req['id'])
    if marker in ('request','later'):
        assert c.events==[] and c.effects==[], 'composite stored review reached own claim/quote/audit'
        assert dump(c.db)==sql_before and c.reviewstate()==fsm and c.snapshot()==before, 'composite stored review changed SQL/FSM before admission'
        assert any('composite' in (e.text or '').lower() and (entry=='price' or e.show_alert) for e in c.log.events), 'explicit composite refusal reason'
        assert c.messages==[] and all(e.kind=='callback_answer' or (entry=='price' and e.kind=='message_answer' and 'composite' in (e.text or '')) for e in c.log.events), 'composite stored review published actionable prompt'
        return
    assert not any('composite' in (e.text or '').lower() for e in c.log.events), 'ordinary stored review permitted'
    assert c.snapshot()['requests'][1]==before['requests'][1], 'review sibling retained'
    events=[e for e in c.events if e[0]!="set_reseller_request_status"]
    prompts=[r for r in c.observed if r[0].kind=='message_answer']
    if entry=='approve':
        assert [e[0] for e in events]==['claim_reseller_request']
        assert events[0][1:3]==((req['id'],9001),{}), 'exact claim target actor'
        assert c.snapshot()['requests'][0]['claimed_by']==9001
        assert len(prompts)==1 and prompts[0][1]['requests'][0]['claimed_by']==9001, 'claim before panel prompt'
        callbacks=[b.callback_data for row in prompts[0][0].reply_markup.inline_keyboard for b in row]
        assert f"resreq_panel:{req['id']}:{c.panel}" in callbacks, 'exact panel pick request panel'
        assert c.reviewstate()==fsm
    elif entry=='panel':
        assert events==[] and c.snapshot()==before
        assert c.reviewstate()==('AdminResellerRequestFlow:waiting_price',{'keep':7,'resreq_request_id':req['id'],'resreq_panel_id':c.panel}), 'exact panel request and panel FSM'
        assert len(prompts)==1 and prompts[0][2]==c.reviewstate(), 'panel FSM before price prompt'
        assert 'هزینه' in prompts[0][0].text
    elif entry=='price':
        assert events==[] and c.snapshot()==before
        final=c.reviewstate();assert final[0]=='AdminResellerRequestFlow:waiting_payment_methods'
        assert final[1]['resreq_price']==12000 and final[1]['resreq_request_id']==req['id'] and final[1]['resreq_panel_id']==c.panel, 'exact stored price request panel'
        assert final[1]['resreq_pm_items']==[[m['key'],m['label']] for m in methods] and final[1]['resreq_pm_selected']==[method]
        assert len(prompts)==1 and prompts[0][2]==final and '12,000' in prompts[0][0].text, 'price FSM before methods prompt'
    elif entry=='toggle':
        assert events==[] and c.snapshot()==before
        assert c.reviewstate()==(state,{**data,'resreq_pm_selected':[]}), 'exact toggle method persistence'
        edits=[r for r in c.observed if r[0].kind=='edit_reply_markup']
        assert len(edits)==1 and edits[0][2]==c.reviewstate(), 'toggle persists before markup'
    else:
        audit_boundary=next(e for e in events if e[0]=='log_admin_action')
        assert audit_boundary[3]['requests'][0]==c.snapshot()['requests'][0], 'selected quote persisted before audit'
        assert audit_states==[(None,{})], 'confirmation clears before audit'
        assert c.messages and c.messages[0][3]['audits']==prior_audits+[(9001,'reseller_request_quote',f"درخواست #{req['id']} | کاربر {OWNER} | هزینه: 12,000 | روش‌ها: {method}",None,None)], 'selected quote audit before customer publication'
        assert [e[0] for e in events]==['quote_reseller_request','log_admin_action'], 'quote before audit'
        assert events[0][1:3]==((req['id'],12000,c.panel,9001,None,None,[method]),{}), 'exact quote request price panel actor methods'
        assert events[0][4]==(None,{}), 'FSM clear before quote persistence'
        target=c.snapshot()['requests'][0]
        assert target['status']=='awaiting_payment' and target['price_toman']==12000 and target['panel_server_id']==c.panel and target['reviewed_by']==9001 and json.loads(target['payment_methods'])==[method], 'exact persisted quotation'
        detail=f"درخواست #{req['id']} | کاربر {OWNER} | هزینه: 12,000 | روش‌ها: {method}"
        assert events[1][1:3]==((9001,'reseller_request_quote',detail),{}), 'exact quotation audit'
        assert events[1][3]['requests'][0]==target, 'quote persists before audit'
        assert c.snapshot()['audits']==prior_audits+[(9001,'reseller_request_quote',detail,None,None)], 'exact retained producer and quotation audit history'
        assert c.reviewstate()==(None,{}), 'confirmation clears FSM'
        assert len(c.messages)==1 and c.messages[0][0]==OWNER, 'exact quotation recipient'
        uid,text,kw,snap,fs=c.messages[0]
        assert snap==c.snapshot() and fs==(None,{}), 'quote audit clear before customer publication'
        callbacks=[b.callback_data for row in kw['reply_markup'].inline_keyboard for b in row]
        assert f"resreq_pay:{req['id']}" in callbacks and '12,000' in text, 'exact quotation payment callback price'
    assert c.snapshot()['fsm']==before['fsm'], 'unrelated requester FSM retained by admin review'
    if entry!='price':assert c.log.events[-1].kind=='callback_answer' or entry=='confirm'
