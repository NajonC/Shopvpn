"""Isolate the newly eligible protected row, preserving static protected rows."""
from mutations import SOURCES, DB, function


def variants(baseline):
    source = function(
        baseline[DB], "_guarded_bulk_invoice_write",
        'f"WHERE {where_sql} AND id IN ({placeholders})",\n                        (new_status, now, *where_params, *chunk),',
        '''f"WHERE {where_sql} AND (id IN ({placeholders}) OR id NOT IN ({','.join(str(int(r['id'])) for r in rows)}))",
                        (new_status, now, *where_params, *chunk),''',
    )
    yield (
        "finding3-newly-eligible-only-update", {DB: source},
        ["tests/integration/test_composite_t053_p11_callback_origins.py::test_signed_ordinary_status_finding3[same_conn-secondary_composite]"],
        "Finding3: update only newly eligible protected row beyond enumerated IDs, retaining static protected rows; race assertion must independently kill",
    )
