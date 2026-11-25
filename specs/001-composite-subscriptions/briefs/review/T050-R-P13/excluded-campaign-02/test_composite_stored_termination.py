"""R20/R21: independently resumed LM admission, authentic producer bytes.

The accepted termination oracle observes real registered handlers, SQL and FSM.
Only the selected stored input changes; producer and SQL methods stay permissive.
"""
import pytest
from tests.integration import test_composite_telegram_termination as legacy
from tests.integration.test_composite_telegram_termination import termination
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment
from tests.integration.test_composite_selected_request_sql import produced


def select_marker(c, marker):
    with c.db._get_conn() as conn:
        conn.execute('ALTER TABLE reseller_requests ADD COLUMN service_kind TEXT')
        conn.execute('ALTER TABLE products ADD COLUMN service_kind TEXT')
        conn.execute("UPDATE products SET service_kind='legacy'")
        selected = c.db.get_reseller_request(c.stored_rid)
        conn.execute('UPDATE reseller_requests SET service_kind=? WHERE id=?',
                     ('composite' if marker == 'request' else 'legacy' if marker == 'legacy' else None, selected['id']))
        if marker in ('later', 'unrelated'):
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",
                         (c.p if marker == 'later' else c.decoy,))
    req = c.db.get_reseller_request(selected['id'])
    assert req['supply_product_id'] == c.sibling
    assert c.db.get_product(c.sibling)['service_kind'] == 'legacy'
    assert c.web._decode_reseller_supply_items(req['request_text']) == [], 'accepted legacy compact decoder characterization'
    if marker == 'request':
        assert all(c.db.get_product(pid)['service_kind'] == 'legacy' for pid in (c.p, c.sibling))
    if marker == 'later':
        assert req['service_kind'] is None and c.db.get_product(c.p)['service_kind'] == 'composite'


@pytest.mark.parametrize('entry', ['reject', 'payreject', 'reason_payment_rejected', 'cancel'])
@pytest.mark.parametrize('marker', ['request', 'later', 'legacy', None, 'unrelated'])
def test_stored_termination(termination, monkeypatch, entry, marker):
    c = termination
    def stored(context, shape):
        req = produced(context)
        context.stored_rid = req['id']
        return req
    def project(context, patcher, ignored):
        select_marker(context, marker)
    monkeypatch.setattr(legacy, 'stored', stored)
    monkeypatch.setattr(legacy, 'project', project)
    legacy.test_termination(c, monkeypatch, entry,
                            'composite' if marker in ('request', 'later') else marker)
