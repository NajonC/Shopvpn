"""T050jb/jc: independent actual pending receipt SQL selection, no caller claim."""
from contextlib import contextmanager
from types import SimpleNamespace
import sqlite3
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from database import Database

OWNER=5101
OTHER=5102

@pytest.fixture
def receipt_db(tmp_path):
    db=Database(str(tmp_path/'receipt.db'));db.init_db(9001)
    db.add_or_update_user(OWNER,'buyer','Buyer');db.add_or_update_user(OTHER,'other','Other')
    db.add_wallet_credit(OWNER,777)
    pid=db.add_product(db.add_category('Synthetic'),'Synthetic',1234)
    with db._get_conn() as conn:
        conn.execute('ALTER TABLE orders ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE orders ADD COLUMN composite_checkout_id TEXT')
    yield SimpleNamespace(db=db,raw=db._get_conn,pid=pid)
    db.close()

def snapshot(c):
    with c.raw() as conn:return list(conn.iterdump())

def add(c,owner=OWNER,status='pending',receipt=None,amount=1234,created='2000',updated='old'):
    key=c.db.create_order(owner,c.pid,amount)
    with c.raw() as conn:conn.execute('UPDATE orders SET status=?,receipt_file_id=?,created_at=? WHERE id=?',(status,receipt,created,key))
    return key

def invoice(c,ref,kind='order',status='new',owner=OTHER):
    key=c.db.create_crypto_invoice('synthetic-'+str(ref)+'-'+kind,kind,ref,owner,7,70)
    with c.raw() as conn:conn.execute('UPDATE crypto_invoices SET status=? WHERE id=?',(status,key))

def row(c,key):
    with c.raw() as conn:return dict(conn.execute('SELECT * FROM orders WHERE id=?',(key,)).fetchone())

def query(c,owner=OWNER):return c.db.get_latest_pending_order_awaiting_receipt(owner)

def check(c,key,owner=OWNER):
    before=snapshot(c)
    for _ in range(2):
        got=query(c,owner)
        assert (dict(got) if got is not None else None)==(row(c,key) if key else None)
        if got is not None:assert type(got) is sqlite3.Row
    assert snapshot(c)==before and c.db.get_wallet_credit(OWNER)==777

@pytest.mark.parametrize('decoy',['foreign','approved','rejected','processing','null_status','receipt','empty_receipt','crypto'])
@pytest.mark.parametrize('amount',[1,1234])
def test_selection_filters_latest_and_readonly(receipt_db,decoy,amount):
    c=receipt_db;add(c);chosen=add(c,amount=amount,created='1900',updated='oldest')
    newer=add(c,owner=OTHER if decoy=='foreign' else OWNER,status={'approved':'approved','rejected':'rejected','processing':'processing','null_status':None}.get(decoy,'pending'),receipt={'receipt':'synthetic-file','empty_receipt':''}.get(decoy),created='2099',updated='newest')
    if decoy=='crypto':invoice(c,newer)
    check(c,chosen)

@pytest.mark.parametrize('status',['new','pending','completed','expired','error','cancelled',None])
def test_crypto_exclusion_ignores_invoice_status_owner_amount(receipt_db,status):
    c=receipt_db;chosen=add(c);blocked=add(c);invoice(c,blocked,status=status)
    check(c,chosen)

@pytest.mark.parametrize('kind',['wallet_topup','custom','reseller','ORDER',''])
def test_unrelated_invoice_kind_numeric_collision_remains_allowed(receipt_db,kind):
    c=receipt_db;add(c);chosen=add(c);invoice(c,chosen,kind=kind)
    check(c,chosen)

@pytest.mark.parametrize('edge',['empty','foreign_only','crypto_only','different_ref','other_owner','after_receipt','after_rejection','after_deletion'])
def test_selection_edges_fresh_read_repeat(receipt_db,edge):
    c=receipt_db;chosen=None;owner=OWNER
    if edge=='foreign_only':add(c,OTHER)
    elif edge=='crypto_only':invoice(c,add(c))
    elif edge=='different_ref':chosen=add(c);invoice(c,chosen+100)
    elif edge=='other_owner':add(c);owner=OTHER;chosen=add(c,OTHER)
    elif edge.startswith('after_'):
        chosen=add(c);latest=add(c);check(c,latest)
        with c.raw() as conn:
            if edge=='after_receipt':conn.execute('UPDATE orders SET receipt_file_id=? WHERE id=?',('synthetic-file',latest))
            elif edge=='after_rejection':conn.execute("UPDATE orders SET status='rejected' WHERE id=?",(latest,))
            else:conn.execute('DELETE FROM orders WHERE id=?',(latest,))
    check(c,chosen,owner)

@pytest.mark.parametrize('fault',['enter','execute','fetchone','exit'])
def test_sql_fault_propagates_exactly_readonly_and_retry(receipt_db,monkeypatch,fault):
    c=receipt_db;chosen=add(c);before=snapshot(c);events=[];active=True
    @contextmanager
    def connection():
        events.append('enter')
        if active and fault=='enter':raise sqlite3.OperationalError('synthetic receipt SQL fault')
        with c.raw() as conn:
            class Proxy:
                def execute(self,sql,args=()):
                    events.append(('execute',sql,args))
                    if active and fault=='execute':raise sqlite3.OperationalError('synthetic receipt SQL fault')
                    cursor=conn.execute(sql,args)
                    class Cursor:
                        def fetchone(self):
                            events.append('fetchone')
                            if active and fault=='fetchone':raise sqlite3.OperationalError('synthetic receipt SQL fault')
                            return cursor.fetchone()
                    return Cursor()
            yield Proxy()
        events.append('exit')
        if active and fault=='exit':raise sqlite3.OperationalError('synthetic receipt SQL fault')
    monkeypatch.setattr(c.db,'_get_conn',connection)
    with pytest.raises(sqlite3.OperationalError,match='^synthetic receipt SQL fault$'):query(c)
    assert snapshot(c)==before
    assert [e if isinstance(e,str) else e[0] for e in events]==['enter','execute','fetchone','exit'][:['enter','execute','fetchone','exit'].index(fault)+1]
    if fault!='enter':assert events[1][2]==(OWNER,) and events[1][1].startswith('SELECT * FROM orders')
    active=False;events.clear()
    assert dict(query(c))==row(c,chosen) and snapshot(c)==before

@pytest.mark.parametrize('association',[None,'synthetic-owned-checkout','synthetic-other-checkout'])
def test_composite_latest_requires_explicit_association_before_selection(receipt_db,association):
    c=receipt_db;add(c);latest=add(c)
    with c.raw() as conn:conn.execute("UPDATE orders SET service_kind='composite',composite_checkout_id=? WHERE id=?",(association,latest))
    before=snapshot(c)
    with pytest.raises(ValueError,match='^composite_unsupported$'):query(c)
    assert snapshot(c)==before


def test_unrelated_composite_older_row_does_not_ban_legacy_latest(receipt_db):
    c=receipt_db;old=add(c);latest=add(c)
    with c.raw() as conn:conn.execute("UPDATE orders SET service_kind='composite' WHERE id=?",(old,))
    check(c,latest)

@pytest.mark.parametrize('kind',['ordinary','custom','renewal'])
def test_supported_order_kinds_and_card_invoice_remain_allowed(receipt_db,kind):
    c=receipt_db;add(c)
    if kind=='renewal':chosen=c.db.create_renewal_order(OWNER,'custom',7,'volume',10,0,1234)
    else:
        chosen=add(c)
        if kind=='custom':
            with c.raw() as conn:conn.execute('UPDATE orders SET is_custom_config=1,product_id=0 WHERE id=?',(chosen,))
    c.db.create_card_to_card_invoice(1,'order',chosen,OWNER,1234,1300,'2099-01-01T00:00:00')
    check(c,chosen)
