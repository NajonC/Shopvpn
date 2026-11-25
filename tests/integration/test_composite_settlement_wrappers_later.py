"""R30: each wrapper owns later-item admission before its independent first effect.

Permissive downstream records actual arguments and persisted invoice status. It
cannot reject a composite or conceal a missing wrapper dispatch/admission.
"""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import _load_miniapp, MAIN_TOKEN
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, OWNER
from tests.integration.test_composite_selected_request_sql import produced
from tests.integration.test_composite_stored_termination import select_marker
def dump(db):
    with db._get_conn() as conn:
        tables=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {t:[tuple(r) for r in conn.execute('SELECT * FROM "'+t+'" ORDER BY rowid')] for t in tables}



@pytest.mark.parametrize('entry', ['generic', 'custom'])
@pytest.mark.parametrize('marker', ['later', 'legacy', None, 'unrelated', 'nonfixed'])
def test_wrappers_later(initial_supply, monkeypatch, entry, marker):
    c=initial_supply;req=produced(c);rid=req['id'];c.stored_rid=rid
    c.db.set_reseller_request_status(rid,'awaiting_payment',price_toman=120000)
    sibling=c.db.create_reseller_request(6102,0,'Untouched',tier_code='vip')
    select_marker(c,marker)
    if marker=='nonfixed':
        c.db.set_reseller_request_status(rid,'awaiting_payment',supply_model='volume_credit',supply_product_id=None,supply_qty=None,request_text='Freeform request')
        with c.db._get_conn() as conn:
            conn.execute("UPDATE reseller_requests SET service_kind='composite' WHERE id=?",(rid,))
            conn.execute("UPDATE products SET service_kind='composite'")
    oid=c.db.create_order(6102,c.decoy,999);assert oid==rid
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(oid,))
    c.db.add_wallet_credit(OWNER,777);c.db.add_wallet_credit(6102,888)
    other=c.db.create_custom_gateway_invoice(72,'untouched','reseller_request',sibling,6102,444)
    iid=c.db.create_custom_gateway_invoice(71,'selected','reseller_request',rid,6102,120000)
    assert iid!=rid
    if entry=='generic':c.db.update_custom_gateway_invoice_status(iid,'completed')
    invoice=c.db.get_custom_gateway_invoice(iid)
    server=_load_miniapp(c.tmp);tenant=SimpleNamespace(db=c.db,bot_token=MAIN_TOKEN,tenant_id='synthetic-tenant')
    trace=[];handoffs=[];updates=[]
    real_update=c.db.update_custom_gateway_invoice_status
    def update(*a,**kw):
        trace.append('status');updates.append((a,kw,dict(c.db.get_custom_gateway_invoice(iid))));return real_update(*a,**kw)
    monkeypatch.setattr(c.db,'update_custom_gateway_invoice_status',update)
    async def downstream(db,selected_tenant,selected_invoice):
        trace.append('handoff')
        handoffs.append((db,selected_tenant,dict(selected_invoice),dict(c.db.get_custom_gateway_invoice(iid)),dump(c.db)))
        return False
    monkeypatch.setattr(server,'_complete_reseller_gateway_payment' if entry=='generic' else '_complete_generic_gateway_payment',downstream)
    before=dump(c.db);error=None
    fn=server._complete_generic_gateway_payment if entry=='generic' else server._complete_custom_gateway_payment
    try:result=asyncio.run(fn(c.db,tenant,invoice))
    except ValueError as exc:error=str(exc);result=None
    if marker=='later':
        assert trace==[] and dump(c.db)==before, 'composite later wrapper reached status/handoff'
        assert error=='composite_unsupported', 'explicit later wrapper composite reason'
        return
    assert error is None, 'permitted wrapper remains allowed'
    assert result==({'status':'ok'} if entry=='generic' else None), 'exact wrapper result'
    assert len(handoffs)==1 and handoffs[0][:3]==(c.db,tenant,dict(invoice)), 'exact wrapper db tenant invoice handoff'
    assert handoffs[0][3]['status']=='completed', 'selected custom invoice completed at actual handoff'
    assert trace==(['handoff'] if entry=='generic' else ['status','handoff']), 'wrapper completion precedes handoff'
    expected=dump(c.db)
    if entry=='custom':
        assert updates==[((iid,'completed'),{},dict(invoice))], 'exact selected invoice completion arguments'
        assert c.db.get_custom_gateway_invoice(iid)['status']=='completed', 'selected wrapper invoice status'
        # All other SQL tables/rows remain untouched. Compare the selected row
        # separately to allow only its documented status and updated_at fields.
        old_rows=before.pop('custom_gateway_invoices');new_rows=expected.pop('custom_gateway_invoices')
        assert before==expected, 'unrelated wrapper request order wallet state retained'
        with c.db._get_conn() as conn:columns=[r[1] for r in conn.execute('PRAGMA table_info(custom_gateway_invoices)')]
        changed={columns.index('status'),columns.index('updated_at')}
        assert len(old_rows)==len(new_rows) and all(a==b if a[0]!=iid else all(x==y for i,(x,y) in enumerate(zip(a,b)) if i not in changed) for a,b in zip(old_rows,new_rows)), 'unrelated invoices and selected fields retained'
        stable=dump(c.db);trace.clear();handoffs.clear();updates.clear()
        assert asyncio.run(fn(c.db,tenant,c.db.get_custom_gateway_invoice(iid))) is None, 'completed custom duplicate returns early'
        assert trace==[] and handoffs==[] and updates==[] and dump(c.db)==stable, 'completed custom duplicate has no effects'
    else:
        assert expected==before and updates==[], 'generic wrapper has no own SQL effects'
