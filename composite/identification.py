"""Read-only composite service and purchase classification for legacy callers."""

from collections.abc import Mapping
import json
from typing import Any

__all__ = [
    "admin_order_is_composite",
    "extract_reseller_supply_product_ids",
    "invoice_is_composite",
    "order_is_composite",
    "payment_ref_is_composite",
    "reseller_request_is_composite",
    "row_is_composite",
    "service_is_composite",
]

COMPOSITE_SERVICE_KIND = "composite"
_RESELLER_SUPPLY_MARKER = "[[RESSELLER_SUPPLY_ITEMS:"
_READ_BY_ID_TABLES = frozenset({
    "products",
    "orders",
    "configs",
    "custom_configs",
    "custom_config_products",
    "test_config_plans",
    "reseller_requests",
})
_DB_GETTERS = {
    "products": "get_product",
    "orders": "get_order",
    "configs": "get_config_by_id",
    "custom_configs": "get_custom_config_by_id",
    "custom_config_products": "get_custom_config_product",
    "test_config_plans": "get_test_config_plan",
    "reseller_requests": "get_reseller_request",
}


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


def _fetch_by_id(db: Any, conn: Any, table: str, row_id: Any) -> Any:
    """Read a single row by primary key via an active ``conn`` or ``db`` getter."""
    if row_id is None:
        return None
    if table not in _READ_BY_ID_TABLES:
        raise ValueError(f"Unsupported lookup table: {table!r}")
    if conn is not None:
        return conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if db is None:
        return None
    getter = getattr(db, _DB_GETTERS[table], None)
    return getter(row_id) if callable(getter) else None


def _fetch_orders_by_config_id(db: Any, conn: Any, config_id: Any) -> list[Any]:
    """Read reverse-linked ``orders`` rows matching ``config_id``."""
    if config_id is None:
        return []
    if conn is not None:
        return conn.execute("SELECT * FROM orders WHERE config_id = ?", (config_id,)).fetchall()
    if db is None:
        return []
    get_conn = getattr(db, "_get_conn", None)
    if not callable(get_conn):
        return []
    with get_conn() as c:
        return c.execute("SELECT * FROM orders WHERE config_id = ?", (config_id,)).fetchall()


def row_is_composite(row: Any) -> bool:
    """Return ``True`` when *row* carries an explicit ``service_kind == 'composite'`` marker."""
    service_kind = _row_get(row, "service_kind")
    return isinstance(service_kind, str) and service_kind == COMPOSITE_SERVICE_KIND


def _order_is_composite(
    db: Any,
    order: Any,
    *,
    conn: Any = None,
    visited_order_ids: frozenset[Any] = frozenset(),
) -> bool:
    if row_is_composite(order):
        return True
    if order is None or (db is None and conn is None):
        return False

    order_id = _row_get(order, "id")
    if order_id is not None:
        if order_id in visited_order_ids:
            return False
        next_visited = visited_order_ids | {order_id}
    else:
        next_visited = visited_order_ids

    if _row_get(order, "is_custom_config"):
        custom_product_id = _row_get(order, "custom_product_id")
        if not custom_product_id:
            return False
        return row_is_composite(
            _fetch_by_id(db, conn, "custom_config_products", custom_product_id)
        )

    if _row_get(order, "is_renewal"):
        target_kind = _row_get(order, "renewal_target_kind")
        target_id = _row_get(order, "renewal_target_id")
        order_user_id = _row_get(order, "user_id")
        if target_id is None:
            return False

        if target_kind == "custom":
            cc = _fetch_by_id(db, conn, "custom_configs", target_id)
            cc_owned = None
            if conn is None and db is not None and order_user_id is not None:
                get_owned = getattr(db, "get_custom_config_owned", None)
                if callable(get_owned):
                    cc_owned = get_owned(target_id, order_user_id)
            if cc is None and cc_owned is None:
                return False
            if cc is not None:
                cc_user_id = _row_get(cc, "user_id")
                if order_user_id is not None and cc_user_id is not None and cc_user_id != order_user_id:
                    return False
                if row_is_composite(cc):
                    return True
            if cc_owned is not None:
                cc_owned_uid = _row_get(cc_owned, "user_id")
                if order_user_id is not None and cc_owned_uid is not None and cc_owned_uid != order_user_id:
                    return False
                if row_is_composite(cc_owned):
                    return True
            target_row = cc if cc is not None else cc_owned
            if _custom_is_composite(db, conn, target_row, visited_order_ids=next_visited):
                return True
            if cc_owned is not None and cc_owned is not target_row:
                key_t = (
                    _row_get(target_row, "product_id"),
                    _row_get(target_row, "source"),
                    _row_get(target_row, "order_id"),
                )
                key_o = (
                    _row_get(cc_owned, "product_id"),
                    _row_get(cc_owned, "source"),
                    _row_get(cc_owned, "order_id"),
                )
                if key_o != key_t:
                    return _custom_is_composite(db, conn, cc_owned, visited_order_ids=next_visited)
            return False

        if target_kind in {"config", "stock"}:
            cfg = _fetch_by_id(db, conn, "configs", target_id)
            if cfg is None:
                return False
            cfg_user_id = _row_get(cfg, "assigned_user_id")
            if order_user_id is not None and cfg_user_id is not None and cfg_user_id != order_user_id:
                return False
            if row_is_composite(cfg):
                return True
            return _config_is_composite(
                db, conn, cfg, target_id, visited_order_ids=next_visited
            )

        return False

    product_id = _row_get(order, "product_id")
    if not product_id:
        return False
    return row_is_composite(_fetch_by_id(db, conn, "products", product_id))


def order_is_composite(db: Any, order: Any, *, conn: Any = None) -> bool:
    """Classify an order via its explicit marker, product namespace, or owned renewal target."""
    return _order_is_composite(db, order, conn=conn)



def admin_order_is_composite(db: Any, order: Any) -> bool:
    """Classify legacy admin decisions, including independently owned targets.

    Admins may inspect the selected service's own metadata even when the order
    names another owner. A terminal lookup fault can only reach the caller's
    ordinary repeat refusal; pending lookup faults must never admit a write.
    """
    try:
        if order_is_composite(db, order):
            return True
        kind = _row_get(order, "renewal_target_kind")
        if _row_get(order, "is_renewal") and kind in {"config", "stock", "custom"}:
            return service_is_composite(
                db, "custom" if kind == "custom" else "config", _row_get(order, "renewal_target_id")
            )
        return False
    except Exception:
        if _row_get(order, "status") == "pending":
            raise
        return False


def _matching_order_is_composite(
    db: Any,
    conn: Any,
    order: Any,
    expected_owner_id: Any,
    *,
    allow_unowned: bool,
    visited_order_ids: frozenset[Any],
) -> bool:
    if order is None:
        return False
    if expected_owner_id is None:
        return allow_unowned and _order_is_composite(
            db, order, conn=conn, visited_order_ids=visited_order_ids
        )
    if _row_get(order, "user_id") != expected_owner_id:
        return False
    return _order_is_composite(
        db, order, conn=conn, visited_order_ids=visited_order_ids
    )


def _config_is_composite(
    db: Any,
    conn: Any,
    service: Any,
    service_id: Any,
    *,
    visited_order_ids: frozenset[Any],
) -> bool:
    product_id = _row_get(service, "product_id")
    if product_id and row_is_composite(_fetch_by_id(db, conn, "products", product_id)):
        return True

    assigned_user_id = _row_get(service, "assigned_user_id")
    seen_order_ids: set[Any] = set()

    order_id = _row_get(service, "order_id")
    if order_id is not None and order_id not in visited_order_ids:
        order_row = _fetch_by_id(db, conn, "orders", order_id)
        if order_row is not None:
            resolved_order_id = _row_get(order_row, "id")
            if resolved_order_id is not None:
                seen_order_ids.add(resolved_order_id)
            if _matching_order_is_composite(
                db,
                conn,
                order_row,
                assigned_user_id,
                allow_unowned=True,
                visited_order_ids=visited_order_ids,
            ):
                return True

    resolved_service_id = _row_get(service, "id")
    lookup_config_id = resolved_service_id if resolved_service_id is not None else service_id
    reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)

    for order_row in reverse_orders:
        rev_order_id = _row_get(order_row, "id")
        if rev_order_id is not None and (
            rev_order_id in seen_order_ids or rev_order_id in visited_order_ids
        ):
            continue
        if _matching_order_is_composite(
            db,
            conn,
            order_row,
            assigned_user_id,
            allow_unowned=True,
            visited_order_ids=visited_order_ids,
        ):
            return True

    return False


def _custom_is_composite(
    db: Any,
    conn: Any,
    service: Any,
    *,
    visited_order_ids: frozenset[Any],
) -> bool:
    product_id = _row_get(service, "product_id")
    if product_id:
        source = _row_get(service, "source")
        table = "test_config_plans" if source == "test" else "custom_config_products"
        if row_is_composite(_fetch_by_id(db, conn, table, product_id)):
            return True

    order_id = _row_get(service, "order_id")
    if order_id is None:
        return False

    owner_id = _row_get(service, "user_id")
    order_row = _fetch_by_id(db, conn, "orders", order_id)
    return _matching_order_is_composite(
        db,
        conn,
        order_row,
        owner_id,
        allow_unowned=False,
        visited_order_ids=visited_order_ids,
    )


def service_is_composite(
    db: Any,
    kind: str,
    service_id: Any,
    *,
    row: Any = None,
    conn: Any = None,
) -> bool:
    """Classify a ``'config'`` or ``'custom'`` service without mutating database state."""
    if kind not in {"config", "custom"}:
        raise ValueError(f"Unsupported service kind: {kind!r}")
    if row_is_composite(row):
        return True
    if (db is None and conn is None) or service_id is None:
        return False

    service = _fetch_by_id(
        db,
        conn,
        "configs" if kind == "config" else "custom_configs",
        service_id,
    )
    if service is None:
        return False
    if row_is_composite(service):
        return True

    if kind == "config":
        return _config_is_composite(
            db, conn, service, service_id, visited_order_ids=frozenset()
        )
    return _custom_is_composite(db, conn, service, visited_order_ids=frozenset())


def extract_reseller_supply_product_ids(request: Any) -> list[int]:
    """Return ordered unique positive product IDs for a ``fixed_product`` reseller request."""
    if request is None or _row_get(request, "supply_model") != "fixed_product":
        return []

    product_ids: list[int] = []
    seen: set[int] = set()

    def _add_pid(raw_pid: Any) -> None:
        if isinstance(raw_pid, bool):
            return
        try:
            pid = int(raw_pid or 0)
        except (TypeError, ValueError):
            return
        if pid > 0 and pid not in seen:
            seen.add(pid)
            product_ids.append(pid)

    _add_pid(_row_get(request, "supply_product_id"))

    text = _row_get(request, "request_text") or ""
    if not isinstance(text, str) or _RESELLER_SUPPLY_MARKER not in text:
        return product_ids

    decoder = json.JSONDecoder()
    pos = 0
    text_len = len(text)
    while True:
        found = text.find(_RESELLER_SUPPLY_MARKER, pos)
        if found == -1:
            break
        idx = found + len(_RESELLER_SUPPLY_MARKER)
        while idx < text_len and text[idx].isspace():
            idx += 1
        try:
            parsed, end_idx = decoder.raw_decode(text, idx)
        except (json.JSONDecodeError, ValueError):
            pos = found + len(_RESELLER_SUPPLY_MARKER)
            continue

        if not text[end_idx:].lstrip().startswith("]]"):
            pos = found + len(_RESELLER_SUPPLY_MARKER)
            continue

        pos = end_idx
        if not isinstance(parsed, list):
            continue

        for item in parsed:
            if not isinstance(item, Mapping):
                continue
            raw_qty = item.get("quantity")
            if raw_qty is not None:
                if isinstance(raw_qty, bool):
                    continue
                try:
                    if int(raw_qty) <= 0:
                        continue
                except (TypeError, ValueError):
                    continue
            _add_pid(item.get("product_id"))

    return product_ids


def reseller_request_is_composite(db: Any, request: Any, *, conn: Any = None) -> bool:
    """Classify a fixed-product reseller supply request via explicit marker or catalog links."""
    if request is None or _row_get(request, "supply_model") != "fixed_product":
        return False
    if row_is_composite(request):
        return True
    if db is None and conn is None:
        return False

    for pid in extract_reseller_supply_product_ids(request):
        if row_is_composite(_fetch_by_id(db, conn, "products", pid)):
            return True
    return False


def payment_ref_is_composite(
    db: Any,
    kind: Any,
    ref_id: Any,
    *,
    conn: Any = None,
) -> bool:
    """Classify a payment reference ``(kind, ref_id)`` in its typed domain table."""
    if ref_id is None or (db is None and conn is None):
        return False
    if kind == "order":
        order = _fetch_by_id(db, conn, "orders", ref_id)
        return _order_is_composite(db, order, conn=conn)
    if kind == "reseller_request":
        req = _fetch_by_id(db, conn, "reseller_requests", ref_id)
        return reseller_request_is_composite(db, req, conn=conn)
    return False


def invoice_is_composite(db: Any, invoice: Any, *, conn: Any = None) -> bool:
    """Classify a payment invoice row via explicit marker or typed ``(kind, ref_id)``."""
    if row_is_composite(invoice):
        return True
    if invoice is None:
        return False
    return payment_ref_is_composite(
        db,
        _row_get(invoice, "kind"),
        _row_get(invoice, "ref_id"),
        conn=conn,
    )
