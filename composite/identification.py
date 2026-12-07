"""Read-only composite service and purchase classification for legacy callers."""

from collections.abc import Mapping
from typing import Any

__all__ = [
    "order_is_composite",
    "row_is_composite",
    "service_is_composite",
]

COMPOSITE_SERVICE_KIND = "composite"


def _row_get(row: Any, key: str, default: Any = None) -> Any:
    """Safely read *key* from a dict-like mapping or ``sqlite3.Row``."""
    if row is None:
        return default
    if isinstance(row, Mapping):
        return row.get(key, default)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def row_is_composite(row: Any) -> bool:
    """Return ``True`` when *row* carries an explicit ``service_kind == 'composite'`` marker."""
    service_kind = _row_get(row, "service_kind")
    return isinstance(service_kind, str) and service_kind == COMPOSITE_SERVICE_KIND


def order_is_composite(db: Any, order: Any) -> bool:
    """Classify an order via its explicit marker or its typed product namespace."""
    if row_is_composite(order):
        return True
    if order is None or db is None:
        return False

    if _row_get(order, "is_custom_config"):
        custom_product_id = _row_get(order, "custom_product_id")
        if custom_product_id is None:
            return False
        return row_is_composite(db.get_custom_config_product(custom_product_id))

    product_id = _row_get(order, "product_id")
    if product_id is None:
        return False
    return row_is_composite(db.get_product(product_id))


def _matching_order_is_composite(
    db: Any,
    order: Any,
    expected_owner_id: Any,
    *,
    allow_unowned: bool,
) -> bool:
    if order is None:
        return False
    if expected_owner_id is None:
        return allow_unowned and order_is_composite(db, order)
    if _row_get(order, "user_id") != expected_owner_id:
        return False
    return order_is_composite(db, order)


def _config_is_composite(db: Any, service: Any, service_id: Any) -> bool:
    product_id = _row_get(service, "product_id")
    if product_id is not None and row_is_composite(db.get_product(product_id)):
        return True

    assigned_user_id = _row_get(service, "assigned_user_id")
    seen_order_ids: set[Any] = set()

    order_id = _row_get(service, "order_id")
    if order_id is not None:
        order_row = db.get_order(order_id)
        if order_row is not None:
            resolved_order_id = _row_get(order_row, "id")
            if resolved_order_id is not None:
                seen_order_ids.add(resolved_order_id)
            if _matching_order_is_composite(db, order_row, assigned_user_id, allow_unowned=True):
                return True

    resolved_service_id = _row_get(service, "id")
    lookup_config_id = resolved_service_id if resolved_service_id is not None else service_id
    with db._get_conn() as conn:
        reverse_orders = conn.execute(
            "SELECT * FROM orders WHERE config_id = ?",
            (lookup_config_id,),
        ).fetchall()

    for order_row in reverse_orders:
        rev_order_id = _row_get(order_row, "id")
        if rev_order_id is not None and rev_order_id in seen_order_ids:
            continue
        if _matching_order_is_composite(db, order_row, assigned_user_id, allow_unowned=True):
            return True

    return False


def _custom_is_composite(db: Any, service: Any) -> bool:
    product_id = _row_get(service, "product_id")
    if product_id is not None:
        source = _row_get(service, "source")
        product = (
            db.get_test_config_plan(product_id)
            if source == "test"
            else db.get_custom_config_product(product_id)
        )
        if row_is_composite(product):
            return True

    order_id = _row_get(service, "order_id")
    if order_id is None:
        return False

    owner_id = _row_get(service, "user_id")
    order_row = db.get_order(order_id)
    return _matching_order_is_composite(db, order_row, owner_id, allow_unowned=False)


def service_is_composite(db: Any, kind: str, service_id: Any, *, row: Any = None) -> bool:
    """Classify a ``'config'`` or ``'custom'`` service without mutating database state."""
    if kind not in {"config", "custom"}:
        raise ValueError(f"Unsupported service kind: {kind!r}")
    if row_is_composite(row):
        return True
    if db is None or service_id is None:
        return False

    service = (
        db.get_config_by_id(service_id)
        if kind == "config"
        else db.get_custom_config_by_id(service_id)
    )
    if service is None:
        return False
    if row_is_composite(service):
        return True

    if kind == "config":
        return _config_is_composite(db, service, service_id)
    return _custom_is_composite(db, service)
