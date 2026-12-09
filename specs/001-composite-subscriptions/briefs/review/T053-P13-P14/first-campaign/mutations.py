"""Deterministic missing, late and overstrict edits of actual Telegram guards."""
import ast
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = 'handlers_user.py'
SOURCES = [SOURCE]
OWNER13 = 'tests/integration/test_composite_t053_p13_entry_boundaries.py::'
OWNER14 = 'tests/integration/test_composite_t053_p14_payment_boundaries.py::'
PREFIX = 'tests/integration/test_composite_telegram_custom_'


def specs():
    selection = PREFIX + 'selection_guards.py::'
    return [
        ('cb_custom_config_start', selection+'test_composite_custom_discovery_refused', 'multiple', selection+'test_legacy_custom_discovery_success', ''),
        ('custom_config_start', OWNER13+'test_custom_admission_before_namespace_or_fsm', 'start-', selection+'test_legacy_custom_discovery_success', ''),
        ('cb_custom_config_pick_product', selection+'test_composite_custom_pick_refused', '', selection+'test_legacy_custom_pick_success', ''),
        ('_custom_config_select_product', OWNER13+'test_custom_admission_before_namespace_or_fsm', 'select-', selection+'test_legacy_custom_pick_success', ''),
        ('cb_custom_config_random_username', OWNER13+'test_custom_admission_before_namespace_or_fsm', 'random-', PREFIX+'random_username_guards.py::test_legacy_random_username_exact', ''),
        ('custom_config_receive_username', OWNER13+'test_custom_admission_before_namespace_or_fsm', 'username-', PREFIX+'username_guards.py::test_legacy_custom_username_exact', ''),
        ('_custom_config_apply_username', OWNER13+'test_custom_admission_before_namespace_or_fsm', 'apply-', PREFIX+'username_guards.py::test_legacy_custom_username_exact', ''),
        ('custom_config_receive_duration', OWNER13+'test_composite_invalid_custom_terms_refused', 'duration-', PREFIX+'duration_guards.py::test_legacy_duration_exact', ''),
        ('custom_config_receive_volume', OWNER13+'test_composite_invalid_custom_terms_refused', 'volume-', PREFIX+'fixed_checkout_guards.py::test_legacy_fixed_checkout_exact', ''),
        ('cb_pay_customgw_custom_config', PREFIX+'customgw_guards.py::test_composite_custom_customgw_refused', 'product-', PREFIX+'customgw_guards.py::test_legacy_custom_customgw_exact', ''),
        ('_ai_finalize_wallet_purchase', 'tests/integration/test_composite_telegram_inline_stock_alerts.py::test_composite_ai_actual_execution_refuses_before_money', '', 'tests/integration/test_composite_telegram_inline_stock_alerts.py::test_inline_stock_threshold_success', 'ai]'),
        ('_custom_config_finalize_order', OWNER14+'test_direct_finalizer_before_money_or_provider', 'composite-', OWNER14+'test_direct_finalizer_before_money_or_provider', 'None-'),
        ('cb_pay_card2card_custom_config', PREFIX+'card_entry_guards.py::test_composite_custom_card_entry_refused', 'product-', PREFIX+'card_entry_guards.py::test_legacy_custom_card_entry_exact', ''),
        ('cb_pay_card_auto_custom_config', PREFIX+'card_auto_guards.py::test_composite_custom_card_entry_refused', 'product-', PREFIX+'card_auto_guards.py::test_legacy_custom_card_entry_exact', ''),
        ('cb_pay_crypto_custom_config', PREFIX+'crypto_guards.py::test_composite_custom_crypto_refused', 'product-', PREFIX+'crypto_guards.py::test_legacy_custom_crypto_exact', ''),
        ('cb_pay_abangateway_custom_config', PREFIX+'abangateway_guards.py::test_composite_custom_abangateway_refused', 'product-', PREFIX+'abangateway_guards.py::test_legacy_custom_abangateway_exact', ''),
        ('cb_pay_blupal_custom_config', PREFIX+'blupal_guards.py::test_composite_custom_blupal_refused', 'product-', PREFIX+'blupal_guards.py::test_legacy_custom_blupal_exact', ''),
        ('cb_pay_noapay_custom_config', PREFIX+'noapay_guards.py::test_composite_custom_noapay_refused', 'product-', PREFIX+'noapay_guards.py::test_legacy_custom_noapay_exact', ''),
        ('receive_custom_config_receipt', OWNER14+'test_receipt_admission_before_media_read', 'product-', PREFIX+'receipt_guards.py::test_legacy_custom_receipt_exact', ''),
        ('_handle_referral_invite_rewards', 'tests/integration/test_composite_gift_admin_issuance.py::test_referral_gift', 'composite-dict-True-helper', 'tests/integration/test_composite_gift_admin_issuance.py::test_referral_gift', 'None-dict-True-helper'),
    ]


def function(source, name):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.AsyncFunctionDef) and n.name == name]
    assert len(nodes) == 1, (name, len(nodes))
    return nodes[0]


def change(source, name, variant):
    fn = function(source, name)
    guards = [n for n in ast.walk(fn) if isinstance(n, ast.If) and (
        'composite_unsupported' in ast.get_source_segment(source, n)
        and ('row_is_composite' in ast.unparse(n.test) or 'has_composite' in ast.unparse(n.test) or '_selected_custom_product_is_composite' in ast.unparse(n.test) or 'order_is_composite' in ast.unparse(n.test))
        or isinstance(n, ast.If) and '_refuse_if_composite_order' in ast.unparse(n.test))]
    # The referral guard is nested inside a product branch; omit ancestor wrappers.
    guards = [g for g in guards if not any(other is not g and g.lineno < other.lineno <= g.end_lineno for other in guards)]
    assert len(guards) == 1, (name, [(g.lineno, ast.unparse(g.test)) for g in guards])
    guard = guards[0]
    lines = source.splitlines(True)
    if variant in ('missing', 'overstrict'):
        line = lines[guard.lineno-1]
        indent = line[:len(line)-len(line.lstrip())]
        lines[guard.lineno-1] = indent + ('if False:\n' if variant == 'missing' else 'if True:\n')
    else:
        assert variant == 'late'
        block = lines[guard.lineno-1:guard.end_lineno]
        del lines[guard.lineno-1:guard.end_lineno]
        old_indent = guard.col_offset
        block = [' ' * (fn.col_offset+4) + s[old_indent:] if s.strip() else s for s in block]
        insert = fn.end_lineno - (guard.end_lineno-guard.lineno+1)
        lines[insert:insert] = ['\n'] + block
    modified = ''.join(lines)
    assert modified != source
    compile(modified, SOURCE, 'exec')
    return modified


def variants(baseline):
    nodes = json.loads((HERE/'review-test-nodeids.json').read_text())
    def select(prefix, contains):
        matches = [n for n in nodes if n.startswith(prefix+'[') and contains in n and n.endswith('dict]')]
        if not matches:
            matches = [n for n in nodes if n.startswith(prefix+'[') and contains in n]
        assert matches, (prefix, contains)
        return [sorted(matches)[0]]
    source = baseline[SOURCE]
    for fn, invalid, contains, valid, valid_contains in specs():
        for variant in ('missing', 'late', 'overstrict'):
            target = select(valid, valid_contains) if variant == 'overstrict' else select(invalid, contains)
            yield fn+'-'+variant, {SOURCE: change(source, fn, variant)}, target, 'FR081/NG02/NG06: '+fn+' '+variant+' admission; selected legacy/missing markers remain allowed'
    def local_edit(fn_name, old, new):
        fn = function(source, fn_name)
        lines = source.splitlines(True)
        part = ''.join(lines[fn.lineno-1:fn.end_lineno])
        assert part.count(old) == 1
        result = ''.join(lines[:fn.lineno-1]) + part.replace(old, new) + ''.join(lines[fn.end_lineno:])
        compile(result, SOURCE, 'exec')
        return result
    helpers = [
        ('catalog-helper-ignore-markers', '_custom_catalog_has_composite', 'any(row_is_composite(p) for p in products)', 'False', 'tests/integration/test_composite_telegram_custom_selection_guards.py::test_composite_custom_discovery_refused', 'multiple'),
        ('catalog-helper-overstrict', '_custom_catalog_has_composite', 'any(row_is_composite(p) for p in products)', 'True', 'tests/integration/test_composite_telegram_custom_selection_guards.py::test_legacy_custom_discovery_success', ''),
        ('selected-helper-ignore-marker', '_selected_custom_product_is_composite', 'return row_is_composite(product)', 'return False', OWNER13+'test_custom_admission_before_namespace_or_fsm', 'username-'),
        ('selected-helper-reject-global', '_selected_custom_product_is_composite', 'if not product_id:\n            return False', 'if not product_id:\n            return True', PREFIX+'wallet_guards.py::test_legacy_full_wallet_success', 'global-'),
        ('order-helper-ignore-product', '_refuse_if_composite_order', '(await asyncio.to_thread(order_is_composite, db, order))', 'row_is_composite(order)', PREFIX+'card_entry_guards.py::test_composite_custom_card_entry_refused', 'product-'),
        ('order-helper-ignore-explicit-order', '_refuse_if_composite_order', 'if order and (await asyncio.to_thread(order_is_composite, db, order)):', 'if order and not row_is_composite(order) and (await asyncio.to_thread(order_is_composite, db, order)):', PREFIX+'card_entry_guards.py::test_composite_custom_card_entry_refused', 'order-'),
    ]
    for name, fn, old, new, prefix, contains in helpers:
        yield name, {SOURCE: local_edit(fn, old, new)}, select(prefix, contains), 'FR081: shared helper must preserve marker provenance and allowed legacy/global transitions'
