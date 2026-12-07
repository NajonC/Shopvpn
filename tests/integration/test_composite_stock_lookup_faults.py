"""T051: classify failed product lookups without changing legacy latch ordering."""
import asyncio

import pytest

import stock_alerts
from tests.integration import test_composite_t051_reminder_connect_native_sql as native
from tests.integration.test_composite_ai_catalog_legacy import dump


@pytest.mark.parametrize("composite", [False, True], ids=["legacy", "composite"])
def test_stock_product_lookup_failure(tmp_path, monkeypatch, caplog, composite):
    db = native._open_db(tmp_path)
    try:
        category = db.add_category("Synthetic catalog")
        product = db.add_product(category, "Lookup fault plan", 1000)
        db.set_setting("low_stock_threshold", "3")
        if composite:
            with db._get_conn() as conn:
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (product,))
        reads = []
        def fail_lookup(pid):
            reads.append(pid)
            raise RuntimeError("synthetic product metadata lookup fault")
        monkeypatch.setattr(db, "get_product", fail_lookup)
        # Count does not itself read products: isolate the guard's failed read
        # from ordinary preflight, and detect any entry into legacy stock logic.
        counts = []
        def count(pid):
            counts.append(pid)
            return 0
        monkeypatch.setattr(db, "count_available_configs", count)
        messages = []
        async def send(uid, text):
            messages.append((uid, text))
        before = dump(db)
        try:
            asyncio.run(stock_alerts.check_and_notify_low_stock(send, db, product))
        except RuntimeError as error:
            outcome = str(error)
        else:
            outcome = None
        if composite:
            assert outcome is None, "composite metadata fallback must refuse explicitly before legacy effects"
            assert counts == [] and reads == [product]
            assert dump(db) == before
            assert "composite" in caplog.text.lower() and "stock" in caplog.text.lower()
        else:
            assert outcome == "synthetic product metadata lookup fault"
            assert counts == [product]
            assert reads == [product, product]
            with db._get_conn() as conn:
                assert conn.execute("SELECT low_stock_alert_sent FROM products WHERE id=?", (product,)).fetchone()[0] == 1
        assert messages == []
    finally:
        db.close()
