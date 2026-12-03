"""R43/R44: real SQL follows invoice kind/ref into a fixed request's supply product."""
from datetime import datetime,timedelta
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import extra_gateway_registry
from tests.integration.test_composite_ai_catalog_legacy import dump
OWNER=9001;BUYER=5001
MODES=('protected','legacy','unrelated_order','wallet_collision','unrelated_request')
ENTRIES=('list_all','list_gateway','open','expire','purge','cancel')
CASES=[(entry,mode) for entry in ENTRIES for mode in MODES]
class Clock(datetime):
    @classmethod
    def utcnow(cls):return cls(2026,12,3,12,0,0)

@pytest.fixture
def request_sql(tmp_path,monkeypatch):
    monkeypatch.setattr(database,'datetime',Clock)
    db=database.Database(str(tmp_path/'main.db'));db.init_db(OWNER);db.add_or_update_user(BUYER,'buyer','Buyer')
    category=db.add_category('Supply');selected=db.add_product(category,'Selected supply',1000);other=db.add_product(category,'Other supply',1000);ordinary=db.add_product(category,'Ordinary order product',1000)
    db.create_reseller_request(BUYER,10,'Unrelated nonfixed')
    rid=db.create_reseller_request(BUYER,0,'Selected fixed',supply_model='fixed_product',supply_product_id=selected,supply_qty=3,bot_choice='none')
    allowed=db.create_reseller_request(BUYER,0,'Allowed fixed',supply_model='fixed_product',supply_product_id=ordinary,supply_qty=2,bot_choice='none')
    unrelated=db.create_reseller_request(BUYER,0,'Unrelated fixed',supply_model='fixed_product',supply_product_id=other,supply_qty=4,bot_choice='none')
    db.set_reseller_request_status(rid,'awaiting_payment',price_toman=900,payment_method='zarinpal')
    db.create_order(BUYER,ordinary,1000);assert db.create_order(BUYER,ordinary,1000)==rid
    db.create_topup(BUYER,1000);assert db.create_topup(BUYER,1000)==rid
    # Synthetic optional discriminator storage only; no production DDL changes.
    with db._get_conn() as conn:
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
        conn.execute("INSERT INTO extra_gateway_invoices(id,gateway,kind,ref_id,user_id,amount_toman,payable_amount,status) VALUES(100,'tgstars','wallet_topup',90000,?,900,901,'completed')",(BUYER,))
    return SimpleNamespace(db=db,rid=rid,allowed=allowed,unrelated=unrelated,selected=selected,other=other)

def seed(c,mode):
    with c.db._get_conn() as conn:
        conn.execute('UPDATE products SET service_kind=NULL')
        if mode in {'protected','wallet_collision'}:conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.selected,))
        elif mode=='legacy':conn.execute("UPDATE products SET service_kind='legacy' WHERE id=?",(c.selected,))
        if mode=='unrelated_order':conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(c.rid,))
        if mode=='unrelated_request':conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.other,))

def rows(c):
    with c.db._get_conn() as conn:return {r['id']:dict(r) for r in conn.execute('SELECT * FROM extra_gateway_invoices ORDER BY id')}
def add(c,kind,ref,status='pending',gateway='zarinpal',created='2026-12-01 00:00:00',updated='2026-12-01T00:00:00'):
    c.invoice_serial=getattr(c,'invoice_serial',0)+1
    ident=c.db.create_extra_invoice(gateway,kind,ref,BUYER,900,901,'remote-'+str(ref),'request-'+str(ref)+'-'+str(c.invoice_serial),'https://pay.example.invalid/'+str(ref),{'retained':ref})
    with c.db._get_conn() as conn:conn.execute('UPDATE extra_gateway_invoices SET status=?,created_at=?,updated_at=? WHERE id=?',(status,created,updated,ident))
    assert ident!=ref
    return ident

@pytest.mark.parametrize('entry,mode',CASES,ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_extra_request_sql(request_sql,entry,mode):
    c=request_sql;db=c.db;seed(c,mode);kind='wallet_topup' if mode=='wallet_collision' else 'reseller_request'
    if entry.startswith('list') or entry=='open':
        # Selected protected invoice is first under the caller's own ordering.
        chosen=add(c,kind,c.rid,'new') if entry=='open' else None
        allowed=add(c,'reseller_request',c.allowed,'pending')
        wallet=add(c,'wallet_topup',c.rid,'new')
        other_gateway=add(c,'wallet_topup',c.rid,'pending','aqayepardakht')
        stars=add(c,'wallet_topup',c.rid,'pending','tgstars')
        terminal=add(c,'wallet_topup',c.rid,'completed')
        if chosen is None:chosen=add(c,kind,c.rid,'new')
        before=rows(c);snapshot=dump(db)
        allowed_ids=[allowed,wallet,other_gateway,stars,terminal,100]+([] if mode=='protected' else [chosen])
        expected=sorted([i for i in allowed_ids if entry!='list_gateway' or before[i]['gateway']=='zarinpal'],reverse=entry!='open')
        if entry=='open':expected=sorted(i for i in allowed_ids if before[i]['status'] in {'new','pending'} and before[i]['gateway']!='tgstars')
        def invoke(limit):return db.list_open_extra_invoices(limit) if entry=='open' else db.list_extra_invoices(limit,'zarinpal' if entry=='list_gateway' else None)
        result=invoke(1)
        assert [dict(r) for r in result]==[before[i] for i in expected[:1]],'selected fixed-request SQL exclusion before limit/order/gateway/open selection'
        assert [dict(r) for r in invoke(50)]==[before[i] for i in expected],'exact allowed invoice selection and ordering'
        assert dump(db)==snapshot,'selected invoice listing has no writes'
        return
    if entry=='expire':
        cutoff=(Clock.utcnow()-timedelta(minutes=int(extra_gateway_registry.GATEWAYS['zarinpal']['ttl_minutes']))).strftime('%Y-%m-%d %H:%M:%S')
        chosen=add(c,kind,c.rid,'pending');a=add(c,'reseller_request',c.allowed,'new');b=add(c,'reseller_request',c.allowed,'pending')
        add(c,'wallet_topup',c.rid,'pending',created=cutoff)
        add(c,'reseller_request',c.allowed,'completed')
        add(c,'reseller_request',c.allowed,'pending','unknown-gateway')
        add(c,'reseller_request',c.allowed,'new',created='2026-12-03 12:00:00')
        before=rows(c);expected={i:dict(r) for i,r in before.items()}
        for i in [a,b]+([] if mode=='protected' else [chosen]):expected[i].update(status='expired',updated_at=Clock.utcnow().isoformat())
        snapshot=dump(db);assert db.expire_stale_extra_invoices() is None
        assert rows(c)==expected,'selected fixed-request bulk expiry preserves protected bytes and exact eligible status/timestamp'
    elif entry=='purge':
        cutoff=(Clock.utcnow()-timedelta(days=7)).isoformat()
        chosen=add(c,kind,c.rid,'completed',updated='2026-11-01T00:00:00')
        a=add(c,'reseller_request',c.allowed,'expired',updated='2026-11-01T00:00:00')
        b=add(c,'reseller_request',c.allowed,'cancelled',created='2026-11-01T00:00:00',updated=None)
        add(c,'wallet_topup',c.rid,'completed',updated=cutoff)
        add(c,'reseller_request',c.allowed,'pending',created='2026-11-01T00:00:00',updated='2026-11-01T00:00:00')
        add(c,'reseller_request',c.allowed,'expired',created='2026-11-01T00:00:00',updated='2026-12-03T12:00:00')
        before=rows(c);expected={i:r for i,r in before.items() if i not in [a,b]+([] if mode=='protected' else [chosen])}
        snapshot=dump(db);assert db.purge_old_extra_invoices(7) is None
        assert rows(c)==expected,'selected fixed-request purge preserves protected bytes and exact terminal cutoff/coalesce selection'
    else:
        chosen=add(c,kind,c.rid);add(c,'reseller_request',c.allowed);add(c,'wallet_topup',c.rid)
        before=rows(c);expected={i:r for i,r in before.items() if i!=chosen or mode=='protected'};snapshot=dump(db);error=None;result=None
        try:result=db.cancel_and_delete_extra_invoice(chosen)
        except ValueError as exc:error=str(exc)
        assert rows(c)==expected,'selected fixed-request cancellation before DELETE preserves exact ID siblings and wallet collision'
        if mode=='protected':assert error is not None and 'composite' in error.lower(),'explicit selected fixed-request cancellation refusal'
        else:assert error is None and result is None,'permitted selected fixed-request cancellation stays allowed'
    # Only eligible invoice records change; request/catalog/order/wallet/history remain exact.
    assert [x for x in dump(db) if not x.startswith('INSERT INTO "extra_gateway_invoices"')]==[x for x in snapshot if not x.startswith('INSERT INTO "extra_gateway_invoices"')],'maintenance retains all non-invoice state'
