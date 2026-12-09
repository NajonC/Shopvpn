"""Owner checks for admission before AI wallet reads and independent dispatch."""
import asyncio

import pytest

from tests.integration.test_composite_ai_catalog_legacy import catalog, dump
from tests.integration.test_composite_ai_wallet_guards import call, seed
from tests.integration.test_composite_ai_purchase_dispatch import dispatch
from tests.characterization.test_buy_start import shop, stock_product, BUYER, rows
from tests.integration.test_composite_legacy_guards import as_row


@pytest.mark.parametrize("selected", ["stock", "auto"])
@pytest.mark.parametrize("kind", [None, "legacy", "composite"])
def test_wallet_preflight_before_payment_or_balance_reads(catalog, monkeypatch, caplog, selected, kind):
    c = catalog
    pid = getattr(c, selected)
    total = 200000 if selected == "stock" else 400000
    seed(c, total)
    c.inject(pid, kind, "sqlite")
    reads = []
    for name in ["get_product_payment_methods", "get_wallet_credit"]:
        original = getattr(c.db, name)
        def observed(*a, _name=name, _original=original, **kw):
            reads.append(_name)
            return _original(*a, **kw)
        monkeypatch.setattr(c.db, name, observed)
    before = dump(c.db)
    result = call(c, pid)
    if kind == "composite":
        assert result == {"ok": False, "reason": "composite_unsupported"}
        assert reads == [] and c.counts == []
    else:
        assert result == {"ok": True, "product_id": pid, "quantity": 2, "price_toman": total}
        assert reads == ["get_product_payment_methods", "get_wallet_credit"]
        assert c.counts == ([pid] if selected == "stock" else [])
    assert "SECRET-AI-PRODUCT" not in str(result) + caplog.text
    assert dump(c.db) == before


@pytest.mark.parametrize("kind", [None, "legacy", "composite"])
def test_funded_stock_purchase_dispatch_admission(shop, monkeypatch, caplog, kind):
    c = shop
    pid = stock_product(c, links=3)
    c.db.add_wallet_credit(BUYER, 250000)
    c.db.set_setting("deliver_individual_configs_enabled", "0")
    get_product = c.db.get_product
    def selected(product_id):
        row = get_product(product_id)
        if row is None or product_id != pid:
            return row
        value = dict(row)
        if kind is not None:
            value["service_kind"] = kind
        return as_row(value, "sqlite")
    monkeypatch.setattr(c.db, "get_product", selected)
    before = dump(c.db)
    action = {"type": "finalize_wallet_purchase", "product_id": pid, "quantity": 2}
    if kind == "composite":
        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(dispatch(c, monkeypatch, action))
        assert [v for v in dump(c.db) if "ai_" not in v] == [v for v in before if "ai_" not in v]
        assert not any(e.kind == "send_photo" for e in c.log.events)
    else:
        asyncio.run(dispatch(c, monkeypatch, action))
        order = c.db.get_order(1)
        assert (order["status"], order["quantity"], order["wallet_used"], order["final_price"]) == ("approved", 2, 200000, 0)
        assert c.db.get_wallet_credit(BUYER) == 50000
        assert rows(c, "SELECT COUNT(*) FROM configs WHERE is_used=1") == [(2,)]
        assert sum(e.kind == "send_photo" and e.chat_id == BUYER for e in c.log.events) == 2
    assert "SECRET-AI" not in caplog.text
