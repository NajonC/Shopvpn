"""T051 shared identification on real migrated and pre-migration databases.

No service_kind columns are invented on service tables. Ownership and product
namespaces are checked independently of the production classifiers.
"""
import importlib
from types import SimpleNamespace

import pytest

from tests.integration.test_composite_t051_auto_renewal_native_sql import _open_env
from tests.integration.test_composite_legacy_guards import as_row

BUYER = 1001
OTHER = 1002


@pytest.fixture
def identity_env(tmp_path, monkeypatch):
    env = _open_env(tmp_path, monkeypatch, migrated=True, add_ccp_kind=True)
    db = env.db
    category = db.add_category("Identification catalog")
    product = db.add_product(category, "Ordinary stock", 1000)
    custom_product = db.create_custom_config_product("Ordinary custom", env.server_id, flat_price_per_gb=1000)
    test_plan = db.create_test_config_plan("Ordinary test", "test", env.server_id, 1024, 24)
    assert product == custom_product == test_plan
    db.add_configs(product, ["https://sub.example.invalid/identity-stock"])
    with db._get_conn() as conn:
        bank = conn.execute("SELECT id FROM configs").fetchone()[0]
        conn.execute("UPDATE configs SET is_used=1,assigned_user_id=?,expires_at='2030-01-01T00:00:00' WHERE id=?", (BUYER, bank))
    custom = db.add_custom_config(BUYER, env.server_id, "identity_user", 10, 30,
                                  "https://sub.example.invalid/identity-custom",
                                  product_id=custom_product, expires_at="2030-01-01T00:00:00")
    env.ids = SimpleNamespace(product=product, custom_product=custom_product, test_plan=test_plan, config=bank, custom=custom)
    yield env
    db.close()


def mark(db, table, key):
    assert table in {"products", "orders", "custom_config_products", "test_config_plans"}
    with db._get_conn() as conn:
        conn.execute(f"UPDATE {table} SET service_kind='composite' WHERE id=?", (key,))


def target_row(env, kind):
    key = getattr(env.ids, kind)
    return env.db.get_config_by_id(key) if kind == "config" else env.db.get_custom_config_by_id(key)


def parent(env, kind, *, owner=BUYER, reverse=False, product=False):
    db, ids = env.db, env.ids
    # Parent product is distinct so its marker cannot also mark the target product.
    category = db.add_category("Purchase catalog")
    pid = db.add_product(category, "Purchase product", 1000)
    oid = db.create_order(owner, pid, 1000)
    with db._get_conn() as conn:
        conn.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,))
        if reverse:
            assert kind == "config"
            conn.execute("UPDATE orders SET config_id=? WHERE id=?", (ids.config, oid))
        else:
            table = "configs" if kind == "config" else "custom_configs"
            conn.execute(f"UPDATE {table} SET order_id=? WHERE id=?", (oid, getattr(ids, kind)))
    mark(db, "products" if product else "orders", pid if product else oid)
    return oid


@pytest.mark.parametrize("kind", ["config", "custom"])
@pytest.mark.parametrize("product", [False, True], ids=["order", "order_product"])
@pytest.mark.parametrize("owner", [BUYER, OTHER], ids=["current_owner", "foreign_owner"])
def test_forward_purchase_ownership(identity_env, kind, product, owner):
    env = identity_env
    parent(env, kind, owner=owner, product=product)
    classify = importlib.import_module("composite.identification").service_is_composite
    assert classify(env.db, kind, getattr(env.ids, kind)) is (owner == BUYER), "only current owner's originating purchase identifies the service"


@pytest.mark.parametrize("product", [False, True], ids=["order", "order_product"])
@pytest.mark.parametrize("owner", [BUYER, OTHER], ids=["current_owner", "foreign_owner"])
@pytest.mark.parametrize("assigned", [BUYER, None], ids=["assigned", "unassigned"])
def test_reverse_bank_purchase_ownership(identity_env, product, owner, assigned):
    env = identity_env
    parent(env, "config", owner=owner, reverse=True, product=product)
    with env.db._get_conn() as conn:
        conn.execute("UPDATE configs SET assigned_user_id=? WHERE id=?", (assigned, env.ids.config))
    classify = importlib.import_module("composite.identification").service_is_composite
    assert classify(env.db, "config", env.ids.config) is (assigned is None or assigned == owner), "unassigned bank purchase still identifies composite; foreign purchase cannot taint assigned stock"


@pytest.mark.parametrize("kind,source,table,expected", [
    ("config", "custom_config", "products", True),
    ("config", "custom_config", "custom_config_products", False),
    ("config", "custom_config", "test_config_plans", False),
    ("custom", "custom_config", "custom_config_products", True),
    ("custom", "reseller", "custom_config_products", True),
    ("custom", "custom_config", "products", False),
    ("custom", "custom_config", "test_config_plans", False),
    ("custom", "test", "test_config_plans", True),
    ("custom", "test", "products", False),
    ("custom", "test", "custom_config_products", False),
])
def test_direct_product_namespace(identity_env, kind, source, table, expected):
    env = identity_env
    with env.db._get_conn() as conn:
        conn.execute("UPDATE custom_configs SET source=? WHERE id=?", (source, env.ids.custom))
    mark(env.db, table, getattr(env.ids, {"products":"product", "custom_config_products":"custom_product", "test_config_plans":"test_plan"}[table]))
    classify = importlib.import_module("composite.identification").service_is_composite
    assert classify(env.db, kind, getattr(env.ids, kind)) is expected, "product IDs belong to separate namespaces"


@pytest.mark.parametrize("kind", ["config", "custom"])
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
def test_explicit_selected_row_marker(identity_env, kind, representation):
    env = identity_env
    row = dict(target_row(env, kind), service_kind="composite")
    api = importlib.import_module("composite.identification")
    assert api.row_is_composite(as_row(row, representation)) is True
    assert api.service_is_composite(env.db, kind, getattr(env.ids, kind), row=as_row(row, representation)) is True
    assert api.row_is_composite(None) is False
    assert api.row_is_composite({}) is False


@pytest.mark.parametrize("kind", ["config", "custom"])
def test_absent_and_unrelated_parents_preserve_legacy(identity_env, kind):
    env = identity_env
    oid = env.db.create_order(BUYER, env.ids.product, 1000)
    mark(env.db, "orders", oid)
    api = importlib.import_module("composite.identification")
    before = dump(env.db)
    assert api.service_is_composite(env.db, kind, getattr(env.ids, kind)) is False
    assert api.service_is_composite(env.db, kind, 999999) is False
    assert dump(env.db) == before, "identification is read only"


@pytest.mark.parametrize("product", [False, True], ids=["order", "order_product"])
def test_real_transfer_uses_current_owner(identity_env, product):
    env = identity_env
    parent(env, "custom", product=product)
    assert env.db.transfer_custom_config(env.ids.custom, BUYER, OTHER)
    api = importlib.import_module("composite.identification")
    assert api.service_is_composite(env.db, "custom", env.ids.custom) is False, "former owner's purchase must not block transferred ordinary service"
    parent(env, "custom", owner=OTHER, product=product)
    assert api.service_is_composite(env.db, "custom", env.ids.custom) is True


@pytest.mark.parametrize("kind", ["config", "custom"])
def test_pre_migration_legacy(identity_env, tmp_path, monkeypatch, kind):
    root = tmp_path / "premigration"
    root.mkdir()
    env = _open_env(root, monkeypatch, migrated=False)
    try:
        db = env.db
        cat = db.add_category("Old catalog")
        pid = db.add_product(cat, "Old product", 1000)
        oid = db.create_order(BUYER, pid, 1000)
        if kind == "custom":
            key = db.add_custom_config(BUYER, env.server_id, "old_user", 10, 30, "https://sub.example.invalid/old", order_id=oid)
        else:
            db.add_configs(pid, ["https://sub.example.invalid/old-stock"])
            with db._get_conn() as conn:
                key = conn.execute("SELECT id FROM configs").fetchone()[0]
                conn.execute("UPDATE configs SET assigned_user_id=?, order_id=? WHERE id=?", (BUYER, oid, key))
        api = importlib.import_module("composite.identification")
        assert api.service_is_composite(db, kind, key) is False
        assert api.order_is_composite(db, db.get_order(oid)) is False
    finally:
        env.db.close()


@pytest.mark.parametrize("purchase_kind", ["stock", "custom"])
@pytest.mark.parametrize("marker", ["row", "product", "wrong_namespace", "none"])
def test_order_product_namespace(identity_env, purchase_kind, marker):
    env = identity_env
    db, ids = env.db, env.ids
    oid = (db.create_order(BUYER, ids.product, 1000) if purchase_kind == "stock" else
           db.create_custom_config_order(BUYER, 10, "order_user", env.server_id, 1000, custom_product_id=ids.custom_product))
    if marker == "row":
        mark(db, "orders", oid)
    elif marker != "none":
        table = "products" if (purchase_kind == "stock") == (marker == "product") else "custom_config_products"
        mark(db, table, ids.product)
    api = importlib.import_module("composite.identification")
    assert api.order_is_composite(db, db.get_order(oid)) is (marker in {"row", "product"})


@pytest.mark.parametrize("kind", ["config", "custom"])
@pytest.mark.parametrize("owner", [BUYER, OTHER], ids=["current_owner", "foreign_owner"])
def test_origin_custom_product(identity_env, kind, owner):
    env = identity_env
    db = env.db
    cp = db.create_custom_config_product("Origin custom plan", env.server_id, flat_price_per_gb=1000)
    oid = db.create_custom_config_order(owner, 10, "origin_user", env.server_id, 1000, custom_product_id=cp)
    table = "configs" if kind == "config" else "custom_configs"
    with db._get_conn() as conn:
        conn.execute(f"UPDATE {table} SET order_id=? WHERE id=?", (oid, getattr(env.ids, kind)))
    mark(db, "custom_config_products", cp)
    api = importlib.import_module("composite.identification")
    assert api.service_is_composite(db, kind, getattr(env.ids, kind)) is (owner == BUYER)


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reverse"])
def test_unassigned_bank_keeps_linked_purchase(identity_env, reverse):
    env = identity_env
    parent(env, "config", owner=OTHER, reverse=reverse)
    with env.db._get_conn() as conn:
        conn.execute("UPDATE configs SET assigned_user_id=NULL WHERE id=?", (env.ids.config,))
    api = importlib.import_module("composite.identification")
    assert api.service_is_composite(env.db, "config", env.ids.config) is True


def test_reverse_search_checks_all_current_owner_purchases(identity_env):
    env = identity_env
    foreign = parent(env, "config", owner=OTHER, reverse=True)
    ordinary = env.db.create_order(BUYER, env.ids.product, 1000)
    with env.db._get_conn() as conn:
        conn.execute("UPDATE orders SET config_id=? WHERE id=?", (env.ids.config, ordinary))
    api = importlib.import_module("composite.identification")
    assert api.service_is_composite(env.db, "config", env.ids.config) is False
    current = parent(env, "config", reverse=True)
    assert current != foreign
    assert api.service_is_composite(env.db, "config", env.ids.config) is True


def dump(db):
    with db._get_conn() as conn:
        return list(conn.iterdump())
