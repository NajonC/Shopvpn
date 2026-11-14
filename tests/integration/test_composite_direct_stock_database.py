"""T050ft/fu: direct SQL stock count/AUTO caps and latch admission/lifecycle."""
import pytest
from tests.integration.test_composite_telegram_custom_selection_guards import catalog
from tests.integration.test_composite_ai_catalog_legacy import dump


def prepare(c, kind='absent', auto=0, latched=0):
    cat=c.db.add_category('Synthetic stock')
    c.pid=c.db.add_product(cat,'Selected',1000)
    c.other=c.db.add_product(cat,'Sibling',2000)
    c.db.add_configs(c.pid,['https://example.invalid/one','https://example.invalid/two','https://example.invalid/used'])
    c.db.add_configs(c.other,['https://example.invalid/sibling'])
    with c.db._get_conn() as conn:
        conn.execute('UPDATE configs SET is_used=1 WHERE product_id=? AND link=?',(c.pid,'https://example.invalid/used'))
        conn.execute('UPDATE products SET is_auto_provision=?,low_stock_alert_sent=? WHERE id=?',(auto,latched,c.pid))
        if kind!='absent':
            conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
            conn.execute('UPDATE products SET service_kind=? WHERE id=?',(kind,c.pid))
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.other,))


@pytest.mark.parametrize('kind',['absent',None,'legacy'])
@pytest.mark.parametrize('auto',[0,1])
@pytest.mark.parametrize('cap,expected',[('0',10**9),('4',4),('-2',10**9),('invalid',10**9),('',10**9),('2.5',10**9)])
def test_direct_count_legacy(catalog,kind,auto,cap,expected):
    c=catalog;prepare(c,kind,auto);c.db.set_setting('auto_provision_max_qty',cap);before=dump(c.db)
    assert c.db.count_available_configs(c.pid)==(expected if auto else 2)
    assert dump(c.db)==before


@pytest.mark.parametrize('kind',['absent',None,'legacy'])
@pytest.mark.parametrize('stock,threshold,latched,want,final',[(0,1,0,True,1),(1,1,0,True,1),(2,1,0,False,0),(1,1,1,False,1),(2,1,1,False,0),(0,0,0,True,1),(-1,0,0,True,1),(0,-1,0,False,0)])
def test_direct_latch_legacy(catalog,kind,stock,threshold,latched,want,final):
    c=catalog;prepare(c,kind,latched=latched)
    sibling=dict(c.db.get_product(c.other))
    assert c.db.check_low_stock_alert_state(c.pid,stock,threshold) is want
    assert c.db.get_product(c.pid)['low_stock_alert_sent']==final
    assert dict(c.db.get_product(c.other))==sibling
    state=dump(c.db)
    assert c.db.check_low_stock_alert_state(c.pid,stock,threshold) is False and dump(c.db)==state


@pytest.mark.parametrize('entry',['count_available_configs','check_low_stock_alert_state'])
@pytest.mark.parametrize('auto',[0,1])
@pytest.mark.parametrize('latched',[0,1])
def test_direct_composite_refused(catalog,entry,auto,latched):
    c=catalog;prepare(c,'composite',auto,latched);c.db.set_setting('auto_provision_max_qty','4');before=dump(c.db)
    args=(c.pid,) if entry=='count_available_configs' else (c.pid,0,1)
    try:getattr(c.db,entry)(*args)
    except (ValueError,RuntimeError) as error:reason=str(error)
    else:reason=''
    assert 'composite' in reason.lower(), 'missing T052 direct stock database admission'
    assert dump(c.db)==before


def test_direct_latch_rearm(catalog):
    c=catalog;prepare(c,'legacy')
    for stock,want,final in [(1,True,1),(1,False,1),(2,False,0),(1,True,1)]:
        assert c.db.check_low_stock_alert_state(c.pid,stock,1) is want
        assert c.db.get_product(c.pid)['low_stock_alert_sent']==final


def test_direct_missing_product(catalog):
    c=catalog;prepare(c);before=dump(c.db)
    assert c.db.count_available_configs(99999)==0
    assert c.db.check_low_stock_alert_state(99999,0,1) is True
    assert dump(c.db)==before
