"""T051 direct refusal must precede provider acquisition or expiry extension."""
import asyncio

import pytest

import renewal_engine
from tests.integration.test_composite_identification import (
    BUYER, OTHER, dump, identity_env, mark, parent,
)
from tests.integration.test_composite_legacy_guards import as_row


@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("marker", ["row", "direct_product", "forward_order", "forward_product", "reverse_order", "reverse_product"])
def test_bank_refuses_before_extend(identity_env, monkeypatch, marker, representation):
    env = identity_env
    if marker.startswith("forward") or marker.startswith("reverse"):
        parent(env, "config", reverse=marker.startswith("reverse"), product=marker.endswith("product"))
    elif marker == "direct_product":
        mark(env.db, "products", env.ids.product)
    oid = env.db.create_renewal_order(BUYER, "config", env.ids.config, "time", 0, 10, 1000)
    order = dict(env.db.get_order(oid))
    if marker == "row":
        order["service_kind"] = "composite"
    calls = []
    original = env.db.extend_pool_config_expiry
    def extend(*args):
        calls.append(args)
        return original(*args)
    monkeypatch.setattr(env.db, "extend_pool_config_expiry", extend)
    before = dump(env.db)
    with pytest.raises(renewal_engine.RenewalError, match="(?i)composite"):
        asyncio.run(renewal_engine.execute_renewal(env.db, as_row(order, representation)))
    assert calls == [] and dump(env.db) == before, "composite guard must precede expiry extension"


@pytest.mark.parametrize("kind", ["config", "custom"])
@pytest.mark.parametrize("origin", ["none", "foreign_forward", "foreign_reverse", "legacy"])
def test_ordinary_renewal_is_permitted(identity_env, monkeypatch, kind, origin):
    env = identity_env
    if origin == "foreign_reverse" and kind == "custom":
        # A marked stock purchase with the same numeric ID is unrelated to custom service.
        parent(env, "config", reverse=True)
    elif origin.startswith("foreign"):
        parent(env, kind, owner=OTHER, reverse=origin.endswith("reverse"))
    elif origin == "legacy":
        oid = parent(env, kind)
        with env.db._get_conn() as conn:
            conn.execute("UPDATE orders SET service_kind='legacy' WHERE id=?", (oid,))
    calls = []
    class Provider:
        async def update_user(self, *args, **kwargs):
            calls.append((args, kwargs))
    monkeypatch.setattr(renewal_engine, "get_provider", lambda server: Provider())
    oid = env.db.create_renewal_order(BUYER, kind, getattr(env.ids, kind), "time", 0, 10, 1000)
    assert asyncio.run(renewal_engine.execute_renewal(env.db, env.db.get_order(oid))) == "✅ سرویس شما با موفقیت تمدید شد."
    if kind == "config":
        assert env.db.get_config_by_id(env.ids.config)["expires_at"] == "2030-01-11T00:00:00"
        assert calls == []
    else:
        row = env.db.get_custom_config_by_id(env.ids.custom)
        assert row["duration_days"] == 40 and row["expires_at"] == "2030-01-11T00:00:00"
        assert calls == [(("identity_user",), {"add_volume_gb":0, "add_days":10, "reset_usage":False, "preserve_remaining":False})]


@pytest.mark.parametrize("marker", ["order", "order_product", "custom_product", "test_plan"])
def test_custom_refuses_before_provider(identity_env, monkeypatch, marker):
    env = identity_env
    if marker in {"order", "order_product"}:
        parent(env, "custom", product=marker == "order_product")
    elif marker == "custom_product":
        mark(env.db, "custom_config_products", env.ids.custom_product)
    else:
        with env.db._get_conn() as conn:
            conn.execute("UPDATE custom_configs SET source='test',product_id=? WHERE id=?", (env.ids.test_plan, env.ids.custom))
        mark(env.db, "test_config_plans", env.ids.test_plan)
    oid = env.db.create_renewal_order(BUYER, "custom", env.ids.custom, "time", 0, 10, 1000)
    calls = []
    def factory(server):
        calls.append(server)
        raise AssertionError("composite refusal must precede provider acquisition")
    monkeypatch.setattr(renewal_engine, "get_provider", factory)
    before = dump(env.db)
    with pytest.raises(renewal_engine.RenewalError, match="(?i)composite"):
        asyncio.run(renewal_engine.execute_renewal(env.db, env.db.get_order(oid)))
    assert calls == [] and dump(env.db) == before


@pytest.mark.parametrize("kind", ["config", "custom"])
def test_foreign_composite_target_keeps_missing_error(identity_env, monkeypatch, kind):
    env = identity_env
    if kind == "config":
        mark(env.db, "products", env.ids.product)
    else:
        mark(env.db, "custom_config_products", env.ids.custom_product)
    oid = env.db.create_renewal_order(OTHER, kind, getattr(env.ids, kind), "time", 0, 10, 1000)
    before = dump(env.db)
    with pytest.raises(renewal_engine.RenewalError) as exc:
        asyncio.run(renewal_engine.execute_renewal(env.db, env.db.get_order(oid)))
    assert str(exc.value) == "این سرویس دیگر یافت نشد (شاید قبلاً حذف شده)."
    assert dump(env.db) == before, "foreign target marker must remain opaque"
