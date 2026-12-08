"""Independent, match-counted mutations of real T053 admission code."""
import ast
from pathlib import Path
import json

SOURCES = ['miniapp/server.py', 'composite/identification.py']
HERE = Path(__file__).resolve().parent


def function(text, name):
    found = [n for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def patch(text, node, replacement):
    lines = text.splitlines(keepends=True)
    start = sum(map(len, lines[:node.lineno-1]))
    end = sum(map(len, lines[:node.end_lineno]))
    return text[:start] + ''.join(' '*node.col_offset + line + '\n' for line in replacement.splitlines()) + text[end:]


def change(text, fn, old, new, count=1):
    node = function(text, fn)
    segment = '\n'.join(text.splitlines()[node.lineno-1:node.end_lineno])
    assert segment.count(old) == count, (fn, old, segment.count(old))
    return patch(text, node, segment[node.col_offset:].replace(old, new).replace('\n'+' '*node.col_offset, '\n'))


def targets(packet, filepart=None, contain=None):
    nodes = json.loads((HERE / 'review-test-nodeids.json').read_text())[packet]
    result = [node for node in nodes if (filepart is None or filepart in node) and
              (contain is None or contain in node)]
    assert result, (packet, filepart, contain)
    return result


def variants(base):
    text = base['miniapp/server.py']
    catalog = targets('P01', 'customer_gets', 'catalog')
    quote = targets('P01', 'customer_gets', 'quote')
    gateways = targets('P01', 'gets_and_reverse_delete', 'public_gateways')
    checkout = targets('P01', 'purchase_invoice') + targets('P01', 'wallet_stock')
    retrieval = targets('P02', 'miniapp_retrieval_guards')
    selected = targets('P02', 'selected_service_reads')
    own = targets('P02', 't053_p02_selected_bank_reads')
    def emit(name, fn, old, new, cases):
        return name, 'miniapp/server.py', change(text, fn, old, new), cases
    for mode, value in [('missing','False'),('overstrict','True')]:
        yield emit('P01-catalog-'+mode, '_load_legacy_catalog_rows', 'if row_is_composite(p):', f'if {value}:', catalog)
        yield emit('P01-product-'+mode, '_reject_composite_product', 'if row_is_composite(product):', f'if {value}:', quote+gateways+checkout)
        yield emit('P01-request-'+mode, '_reject_composite_order_request', 'if row_is_composite({"service_kind": getattr(body, "service_kind", None)}):', f'if {value}:', checkout)
    for fn, call, cases in [
        ('_require_catalog_user','_load_legacy_catalog_rows(db)',catalog),
        ('_require_tier_quote_user','_reject_composite_product(db, product_id)',quote),
        ('_require_public_gateways_user','_reject_composite_product(db, product_id)',gateways),
        ('_require_order_create_user','_reject_composite_order_request(db, body)',checkout),
    ]:
        yield emit('P01-late-'+fn, fn, call, 'pass  # guard deferred until the handler, after persistence', cases)
    broken = change(text, 'api_create_order', 'product = _reject_composite_order_request(db, body)', 'product = db.get_product(body.product_id)')
    yield 'P01-direct-checkout-missing','miniapp/server.py',broken,targets('P01','wallet_stock')
    late = change(broken, 'api_create_order', 'db.add_wallet_credit(tg_id, -wallet_used)', 'db.add_wallet_credit(tg_id, -wallet_used)\n    _reject_composite_order_request(db, body)')
    yield 'P01-checkout-guard-after-debit','miniapp/server.py',late,targets('P01','wallet_stock')

    ordercases = [n for n in retrieval+selected+own if any(s in n for s in ['[orders-', '[order-'])] + targets('P02', 'gets_and_reverse_delete', 'api_orders')
    customcases = [n for n in retrieval+selected if any(s in n for s in ['[customs-', '[custom-'])]
    subcases = [n for n in retrieval+selected+own if '[sub' in n]
    expiry = [n for n in retrieval+selected if '[expiring' in n]
    history = [n for n in retrieval+selected if '[history' in n]
    # Every early dependency must refuse before auth, even if handler guards remain.
    for fn, call, cases in [
        ('_require_orders_user','_select_legacy_orders(db, tg_user["id"])',ordercases),
        ('_require_custom_configs_user','_select_legacy_custom_configs(db, tg_user["id"])',customcases),
        ('_require_sub_info_user','_select_legacy_sub_info_target(db, tg_user["id"], link)',subcases),
        ('_require_expiring_user','_select_legacy_expiring_rows(db, tg_user["id"])',expiry),
        ('_require_custom_config_history_user','_select_legacy_custom_config_owned(db, custom_config_id, tg_user["id"])',history),
    ]:
        assert cases, fn
        yield emit('P02-late-'+fn,fn,call,'pass  # handler-only guard writes auth first',cases)
    for fn, expr, cases in [
        ('_select_legacy_orders','order_is_composite(db, o)',ordercases),
        ('_select_legacy_orders','service_is_composite(db, "config", c["id"], row=c)',ordercases),
        ('_select_legacy_custom_configs','service_is_composite(db, "custom", c["id"], row=c)',customcases),
        ('_select_legacy_sub_info_target','order_is_composite(db, o)',subcases),
        ('_select_legacy_sub_info_target','service_is_composite(db, "config", match["id"], row=match)',subcases),
        ('_select_legacy_sub_info_target','service_is_composite(db, "custom", match["id"], row=match)',subcases),
        ('_select_legacy_custom_config_owned','service_is_composite(db, "custom", cc["id"], row=cc)',history),
        ('_select_legacy_expiring_rows','row_is_composite(r)',expiry),
        ('_select_legacy_expiring_rows','service_is_composite(db, "custom", r["config_id"], row=owned_cc or r)',expiry),
    ]:
        suffix = expr.split('(')[0]+'-'+('custom' if '"custom"' in expr else 'bank' if '"config"' in expr else 'row')
        for mode, value in [('missing','False'),('overstrict','True')]:
            if fn == '_select_legacy_sub_info_target' and expr == 'order_is_composite(db, o)' and mode == 'missing':
                # Same-owner native bank links also classify the originating
                # order through service_is_composite. Remove the redundant pair
                # to verify loss of the underlying selected-order rule.
                broken = change(text, fn, expr, 'False')
                broken = change(broken, fn, 'service_is_composite(db, "config", match["id"], row=match)', 'False')
                yield 'P02-sub-bank-origin-missing-paired', 'miniapp/server.py', broken, cases
            else:
                yield emit('P02-'+fn+'-'+suffix+'-'+mode,fn,expr,value,cases)
    # Bank expiry has both projection-product and service-origin checks. Remove
    # both to measure loss of the rule rather than claim a redundant single kill.
    broken = change(text,'_select_legacy_expiring_rows','r["product_id"] and row_is_composite(db.get_product(r["product_id"]))','False')
    broken = change(broken,'_select_legacy_expiring_rows','service_is_composite(db, "config", r["config_id"], row=r)','False')
    yield 'P02-expiry-bank-missing-paired','miniapp/server.py',broken,expiry+targets('P02','gets_and_reverse_delete','api_expiring')
    yield emit('P02-expiry-bank-overstrict','_select_legacy_expiring_rows','service_is_composite(db, "config", r["config_id"], row=r)','True',expiry)
    yield emit('P02-omitted-renewal-overstrict','_select_legacy_orders','if o["is_renewal"]:', 'if False:',targets('P02','gets_and_reverse_delete','api_orders'))
    yield emit('P02-omitted-direct-overstrict','_select_legacy_orders','if o["status"] == "approved" and not o["is_custom_config"] and o["id"] in custom_order_ids:', 'if False:',own)
    for value, name in [('True','all-custom'),('False','all-bank')]:
        yield emit('P02-expiry-wrong-domain-'+name,'_expiring_row_is_custom','"custom_username" in row.keys() and row["custom_username"] is not None',value,expiry+targets('P02','gets_and_reverse_delete','api_expiring'))
    yield emit('P02-custom-wrong-namespace','_select_legacy_custom_configs','service_is_composite(db, "custom", c["id"], row=c)','service_is_composite(db, "config", c["id"], row=c)',customcases)
    classifier = base['composite/identification.py']
    # Finding4 specifically distinguishes own bank product from ordinary order.
    yield 'P02-finding4-missing-own-bank-product','composite/identification.py',change(classifier,'_config_is_composite','product_id and row_is_composite(_fetch_by_id(db, conn, "products", product_id))','False'),own
