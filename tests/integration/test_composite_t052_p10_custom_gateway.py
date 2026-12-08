"""T052 P10: real typed custom-gateway invoice creation before reuse or I/O."""
import asyncio
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()

import custom_gateway_payment as payment
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_t052_p04_payment_engines import (
    BUYER, CREATE_SCENARIOS, _init_db, _seed_scenario,
)


@pytest.mark.parametrize("scenario", CREATE_SCENARIOS)
@pytest.mark.parametrize("existing", [False, True])
def test_custom_gateway_typed_admission_before_lookup_reuse_or_io(
    tmp_path, monkeypatch, caplog, scenario, existing,
):
    migrated = scenario != "premigration_order"
    db = _init_db(tmp_path, migrated=migrated, add_ccp_kind=scenario == "custom_product_composite")
    try:
        kind, ref, blocked = _seed_scenario(db, scenario, migrated=migrated)
        config = {"amount_currency": "rial", "amount_multiplier": 2}
        gid = db.create_custom_gateway("synthetic", "Synthetic", config, enabled=True)
        if existing:
            iid = db.create_custom_gateway_invoice(gid, "synthetic-existing", kind, ref, BUYER, 1000,
                                                   invoice_url="https://pay.example.invalid/existing")
        trace = []
        load = payment._load_gateway
        def load_gateway(*a):
            trace.append("load")
            return load(*a)
        monkeypatch.setattr(payment, "_load_gateway", load_gateway)
        monkeypatch.setattr(payment, "API_BASE_URL", "https://shop.example.invalid")
        async def create(self, **kw):
            trace.append(("remote", kw))
            return {"invoice_url": "https://pay.example.invalid/new", "txn_id": "synthetic-remote"}
        monkeypatch.setattr(payment.payment_engine.GenericGateway, "create_invoice", create)
        before = dump(db)
        def invoke():
            return asyncio.run(payment.create_invoice_for(db, "synthetic", BUYER, "synthetic", kind, ref, 1000,
                                                         "SECRET-P10-ORDER", customer_phone="synthetic-phone"))
        if blocked:
            for _ in range(2):
                with pytest.raises(payment.CustomGatewayPaymentError, match="^composite_unsupported$") as error:
                    invoke()
                assert trace == [], "custom invoice reached gateway lookup/reuse/I/O before admission"
                assert dump(db) == before
                assert "SECRET-" not in str(error.value) + caplog.text
            return
        result = invoke()
        selected = db.get_pending_custom_gateway_invoice_for_ref(gid, kind, ref)
        assert selected["user_id"] == BUYER and selected["amount_toman"] == 1000
        if existing:
            assert result == {"invoice_url": "https://pay.example.invalid/existing", "txn_id": "synthetic-existing"}
            assert trace == ["load"] and dump(db) == before
        else:
            assert result == {"invoice_url": "https://pay.example.invalid/new", "txn_id": selected["txn_id"]}
            assert selected["gateway_ref"] == "synthetic-remote"
            assert [x if isinstance(x, str) else x[0] for x in trace] == ["load", "remote"]
            sent = trace[1][1]
            assert sent["amount"] == 20000 and sent["amount_toman"] == 1000 and sent["currency"] == "IRR"
            assert sent["tenant_id"] == "synthetic" and sent["customer_user_id"] == str(BUYER)
            assert sent["customer_phone"] == "synthetic-phone"
            assert selected["kind"] == kind and selected["ref_id"] == ref and selected["status"] == "new"
            stable, calls = dump(db), list(trace)
            assert invoke() == result and dump(db) == stable and trace == calls + ["load"]
    finally:
        db.close()


def test_custom_gateway_composite_refusal_precedes_missing_api_url(tmp_path, monkeypatch):
    db = _init_db(tmp_path, migrated=True)
    try:
        kind, ref, _ = _seed_scenario(db, "order_explicit_composite", migrated=True)
        monkeypatch.setattr(payment, "API_BASE_URL", "")
        with pytest.raises(payment.CustomGatewayPaymentError, match="^composite_unsupported$"):
            asyncio.run(payment.create_invoice_for(db, "", BUYER, "missing", kind, ref, 1000, "SECRET-P10-NAME"))
    finally:
        db.close()
