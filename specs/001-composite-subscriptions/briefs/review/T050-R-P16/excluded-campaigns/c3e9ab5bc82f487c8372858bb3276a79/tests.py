"""R25 singleton: independent pay/helper/cancel LM admission, real producer bytes.

The payment callback has a permissive downstream observing seam. The direct
helper retains its real reads and keyboard, independent of that seam.
"""
import asyncio
import pytest
from tests._harness.legacy_bot import FakeMessage,FakeUser,FakeCallbackQuery,find_handler
from tests.integration import test_composite_user_request_menu_cancel as legacy
from tests.integration.test_composite_user_request_menu_cancel import user_request
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,OWNER
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker


def prepare(c, marker, status):
    req=produced(c)
    c.stored_rid=req['id']
    c.db.set_setting('card_to_card_enabled','1')
    methods=[m for m in c.db.get_payment_methods_catalog(True) if m['key']!='wallet']
    assert methods
    c.method=methods[0]['key'];c.label=methods[0]['label'];c.tier='gold'
    c.db.set_reseller_request_status(req['id'],status,price_toman=12000,payment_methods=__import__('json').dumps([c.method]))
    sibling=c.db.create_reseller_request(6102,0,'Untouched',tier_code='vip')
    c.db.set_reseller_request_status(sibling,status)
    select_marker(c,marker)
    if marker=='nonfixed':
        c.tier=None
        c.db.set_reseller_request_status(req['id'],status,tier_code=None,supply_model='volume_credit',supply_product_id=None,supply_qty=None,request_text='Freeform request')
        with c.db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?",(req['id'],))
            conn.execute("UPDATE products SET service_kind='composite'")
    c.events.clear();c.effects.clear();c.messages.clear();c.reads.clear()
    return dict(c.db.get_reseller_request(req['id']))


def pay(c,req,monkeypatch):
    handler=find_handler(c.router,'callback_query','reseller_request_pay')
    cell=handler.__closure__[handler.__code__.co_freevars.index('_send_reseller_payment_menu')]
    old=cell.cell_contents;handoffs=[]
    async def downstream(target,selected):
        handoffs.append((target,dict(selected),c.snapshot(),list(c.reads),list(c.log.events)))
    cell.cell_contents=downstream
    msg=FakeMessage(c.log,OWNER,from_user=FakeUser(OWNER),text='Synthetic request menu')
    call=FakeCallbackQuery(c.log,FakeUser(OWNER),f"resreq_pay:{req['id']}",msg)
    try:asyncio.run(c.router.propagate_event('callback_query',call,bot=c.bot))
    finally:cell.cell_contents=old
    return msg,handoffs


CASES=[(e,m,'awaiting_bot_info' if e=='cancel' else 'awaiting_payment')
       for e in ('pay','menu','cancel') for m in ('request','later','legacy',None,'unrelated','nonfixed')]
CASES += [('cancel','legacy','awaiting_payment'),('cancel','nonfixed','awaiting_payment')]

@pytest.mark.parametrize('entry,marker,status',CASES)
def test_user_selectors(user_request,monkeypatch,entry,marker,status):
    c=user_request
    # Reuse established exact positive/menu/cancellation oracle without editing it.
    monkeypatch.setattr(legacy,'prepare',lambda context,patcher,ignored,state:prepare(context,marker,status))
    negative=marker in ('request','later')
    if entry=='menu':
        legacy.test_user_request_menu(c,monkeypatch,'menu','composite' if negative else marker)
    elif entry=='cancel':
        legacy.test_user_request_cancel(c,monkeypatch,'composite' if negative else marker,status)
    else:
        req=prepare(c,marker,status);before=c.snapshot()
        target,handoffs=pay(c,req,monkeypatch)
        if negative:
            legacy.refusal(c,before)
            assert handoffs==[], 'composite pay reached downstream handoff'
            return
        assert c.events==[] and c.effects==[] and c.reads==[] and c.snapshot()==before
        assert [e.kind for e in c.log.events]==['callback_answer'], 'pay positive acknowledgment before downstream'
        e=c.log.events[0]
        assert e.text is None and not e.show_alert and e.chat_id is None and target.chat.id==OWNER, 'exact pay acknowledgment target'
        assert handoffs==[(target,req,before,[],[e])], 'exact pay selected request target snapshot before handoff'
