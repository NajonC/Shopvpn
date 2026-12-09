"""Deterministic mutations of real production admission guards, never a reference."""
from pathlib import Path
import ast
import json
import textwrap

HERE = Path(__file__).resolve().parent
SOURCES = ['handlers_user.py', 'composite/identification.py']
NODES = json.loads((HERE / 'review-test-nodeids.json').read_text())


def case(function, *parts):
    matches = [n for n in NODES if ('::' + function) in n and all(p in n.split('::')[-1] for p in parts)]
    assert matches, (function, parts)
    return sorted(matches)[0]


def function(source, name):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1, (name, len(nodes))
    return nodes[0]


def change(source, node, replacement):
    lines = source.splitlines(keepends=True)
    return ''.join(lines[:node.lineno-1]) + replacement + ''.join(lines[node.end_lineno:])


def replace_in_function(source, name, old, new):
    node = function(source, name)
    lines = source.splitlines(keepends=True)
    body = ''.join(lines[node.lineno-1:node.end_lineno])
    assert body.count(old) == 1, (name, old, body.count(old))
    return ''.join(lines[:node.lineno-1]) + body.replace(old, new) + ''.join(lines[node.end_lineno:])


def guard(source, name, needle):
    nodes = [n for n in function(source, name).body if needle in ast.get_source_segment(source, n)]
    assert len(nodes) == 1, (name, needle, len(nodes))
    return nodes[0]


def move_guard(source, name, node, anchor):
    candidates = [n for n in ast.walk(function(source, name)) if isinstance(n, ast.stmt)
                  and n.lineno > node.end_lineno and anchor in ast.get_source_segment(source, n)]
    assert candidates, (name, anchor)
    target = min(candidates, key=lambda n: (n.end_lineno-n.lineno, n.lineno))
    lines = source.splitlines(keepends=True)
    block = textwrap.indent(textwrap.dedent(''.join(lines[node.lineno-1:node.end_lineno])), ' ' * target.col_offset)
    # The insertion is later than the removal, so original line offsets remain valid.
    result = ''.join(lines[:node.lineno-1] + lines[node.end_lineno:target.end_lineno]) + block + ''.join(lines[target.end_lineno:])
    ast.parse(result)
    return result


def variants(baseline):
    src = baseline['handlers_user.py']
    reads = 'test_composite_read_refuses_before_effects'
    legacy_reads = 'test_legacy_read_exact_boundary'
    entries = []
    for action, name, anchor in [
        ('view','cb_my_orders_view','await call.answer()'),
        ('refresh','cb_my_orders_refresh','text = await _my_orders_item_text(item)'),
        ('inquiry','cb_service_inquiry','await call.answer()'),
        ('links','cb_my_orders_links','await call.answer()'),
        ('qr','cb_service_qr','await call.answer()'),
        ('history','cb_service_history','db.get_custom_config_history'),
    ]:
        entries.append((name, '_require_non_composite_my_orders_item', anchor,
                        case(reads, '['+action+'-custom-'), case(legacy_reads, '['+action+'-custom-')))
    for action, name, anchor in [
        ('cut_ask','cb_service_cut_ask','await call.answer()'),
        ('cut_confirm','cb_service_cut_confirm','provider.revoke_credentials'),
    ]:
        entries.append((name, '_require_non_composite_my_orders_item', anchor,
                        case('test_composite_destruction_refused_before_effects','['+action+'-custom-'),
                        case('test_legacy_destruction_exact','['+action+'-custom-')))
    entries += [
        ('cb_service_toggle','_require_non_composite_my_orders_item','provider.set_enabled',
         case('test_composite_entry_before_any_effect','[toggle-'),case('test_legacy_toggle_exact_effects')),
        ('cb_service_renew_start','_require_non_composite_my_orders_item','await call.answer()',
         case('test_composite_entry_before_any_effect','[renew-full-'),case('test_legacy_renew_entry_exact_menu_or_state','[full-')),
        ('cb_service_rename_ask','_refuse_if_composite_my_orders_item','await state.update_data',
         case('test_composite_rename_entry_refused'),case('test_legacy_rename_entry_exact')),
        ('service_rename_receive','_is_composite_my_orders_item','if not re.fullmatch',
         case('test_composite_submission_precedes_validation','service_rename_receive'),case('test_legacy_rename_submission_exact')),
        ('cb_service_autorenew_toggle','_refuse_if_composite_my_orders_item','db.set_custom_config_auto_renew',
         case('test_composite_autorenew_refused'),case('test_legacy_autorenew_exact_toggle')),
        ('cb_service_transfer_ask','_refuse_if_composite_my_orders_item','await state.update_data',
         case('test_composite_transfer_entry_refused'),case('test_legacy_transfer_entry_exact')),
        ('service_transfer_receive','_is_composite_my_orders_item','if not text.isdigit()',
         case('test_composite_submission_precedes_validation','service_transfer_receive'),case('test_legacy_transfer_receive_exact')),
        ('cb_service_transfer_confirm','_refuse_if_composite_my_orders_item','db.transfer_custom_config',
         case('test_composite_transfer_confirm_refused'),case('test_legacy_transfer_confirm_exact')),
        ('_process_renewal_order','_require_non_composite_renewal_service','db.add_wallet_credit',
         case('test_direct_reverse_bank_purchase_marker','[composite]'),case('test_direct_reverse_bank_purchase_marker','[legacy]')),
        ('receive_renewal_amount','_require_non_composite_renewal_service','if not text.isdigit()',
         case('test_amount_composite_precedes_invalid_input','[selected]'),case('test_legacy_checkout_exact_wallet_order_state','amount-custom-time')),
        ('cb_service_renew_pick','_require_non_composite_renewal_service','await call.answer()',
         case('test_composite_target_before_wallet_order','pick-custom-full'),case('test_legacy_checkout_exact_wallet_order_state','pick-custom-full')),
        ('cb_service_renew_pick','row_is_composite(product)','await call.answer()',
         case('test_composite_selected_product_before_wallet'),case('test_legacy_checkout_exact_wallet_order_state','pick-custom-full')),
    ]
    for index, (name, needle, anchor, neg, pos) in enumerate(entries):
        node = guard(src, name, needle)
        label = f'{index+1:02d}-{name}' + ('-sku' if needle == 'row_is_composite(product)' else '')
        yield label+'-missing', {'handlers_user.py': change(src,node,'')}, [neg], f'{name}: missing selected-service/SKU admission; no effects permitted'
        yield label+'-late', {'handlers_user.py': move_guard(src,name,node,anchor)}, [neg], f'{name}: admission moved after actual validation/FSM/UI/money/provider boundary {anchor}'
        if isinstance(node,ast.If):
            lines = src.splitlines(keepends=True)
            replacement = ' '*node.col_offset+'if True:\n'+''.join(lines[node.lineno:node.end_lineno])
        else:
            replacement = ' '*node.col_offset+'raise ValueError("composite_unsupported")\n'
        yield label+'-overstrict', {'handlers_user.py': change(src,node,replacement)}, [pos], f'{name}: valid legacy/missing marker must remain admitted'

    extras = []
    extras.append(('selected-custom-row-loss',replace_in_function(src,'_classify_my_orders_item',
        'return _row_matches_owner(cc, "user_id", user_tg_id) and service_is_composite(db, "custom", cc["id"], row=cc)',
        'return False'),[case(reads,'[view-custom-')],'Selected projected custom row cannot bypass read admission'))
    extras.append(('selected-order-row-loss',replace_in_function(src,'_classify_my_orders_item',
        'return _row_matches_owner(selected_order, "user_id", user_tg_id) and order_is_composite(db, selected_order)',
        'return False'),[case(reads,'[view-order-')],'Selected projected originating purchase cannot bypass bank read admission'))
    extras.append(('independent-callback-loss',replace_in_function(src,'_classify_renewal_service',
        'if cb_id:', 'if False:'),[case('test_direct_process_checks_both_independent_selections','[selected]')],
        'Direct checkout independently guards callback service when actual target is legacy'))
    extras.append(('independent-target-loss',replace_in_function(src,'_classify_renewal_service',
        'return _classify_renewal_target(user_tg_id, target_kind, target_id)','return False'),
        [case('test_direct_process_checks_both_independent_selections','[stored]')],
        'Direct checkout independently guards actual target when callback service is legacy'))
    extras.append(('hidden-callback-fallback-loss',replace_in_function(src,'_classify_renewal_service',
        'if isinstance(cb_id, str) and len(cb_id) >= 2 and cb_id[1:].isdigit():','if False:'),
        [case('test_direct_hidden_callback_independent_of_legacy_target')],
        'Hidden composite bank callback cannot enter independent helper through legacy actual target'))
    extras.append(('owner-filter-loss',replace_in_function(src,'_row_matches_owner','return owner == user_tg_id','return True'),
        [case('test_renewal_flow_foreign_owner_opaque','receive_amount-bank_cfg_product')],
        'Foreign bank target must retain opaque refusal; composite marker must not disclose its identity'))
    extras.append(('null-owner-context-loss',replace_in_function(src,'_owned_config_context',
        'resolved_id = cfg["id"] if "id" in cfg.keys() else config_id','return None, None\n        resolved_id = cfg["id"] if "id" in cfg.keys() else config_id'),
        [case('test_direct_hidden_callback_independent_of_legacy_target')],
        'Approved bank ownership without assigned_user_id still guards hidden services'))
    for label, edit, selected, rule in extras:
        yield label, {'handlers_user.py':edit}, selected, rule

    identification = baseline['composite/identification.py']
    typed_loss = replace_in_function(identification,'_custom_is_composite',
        'table = "test_config_plans" if source == "test" else "custom_config_products"',
        'table = "custom_config_products"')
    yield 'typed-test-origin-loss', {'composite/identification.py':typed_loss}, [case('test_service_reads_custom_parent_composite_refused','[inquiry-test_plan_inactive]')], 'Inactive typed test origin still classifies composite before service reads'
    typed_strict = replace_in_function(identification,'_custom_is_composite',
        'table = "test_config_plans" if source == "test" else "custom_config_products"',
        'table = "products"')
    yield 'typed-namespace-overstrict', {'composite/identification.py':typed_strict}, [case('test_renewal_flow_bidirectional_numeric_id_collisions','custom_vs_comp_testplan-renew_pick')], 'Legacy custom/test domain cannot borrow composite status from a numeric product-ID collision'
    foreign = replace_in_function(identification,'_matching_order_is_composite',
        'if _row_get(order, "user_id") != expected_owner_id:', 'if False:')
    yield 'foreign-reverse-origin-overstrict', {'composite/identification.py':foreign}, [case('test_reverse_bank_service_admission','[foreign_composite-cb_my_orders_view-')], 'Foreign composite reverse purchase cannot contaminate owned legacy bank service'
    strict = replace_in_function(identification,'row_is_composite',
        'return isinstance(service_kind, str) and service_kind == COMPOSITE_SERVICE_KIND',
        'return service_kind in (None, COMPOSITE_SERVICE_KIND)')
    yield 'missing-marker-overstrict', {'composite/identification.py':strict}, [case(legacy_reads,'[view-custom-None-')], 'Missing service_kind remains a supported legacy schema'
    no_reverse = replace_in_function(identification,'_config_is_composite',
        'reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)', 'reverse_orders = []')
    combined = replace_in_function(src,'_classify_my_orders_item',
        'return _row_matches_owner(selected_order, "user_id", user_tg_id) and order_is_composite(db, selected_order)','return False')
    combined = replace_in_function(combined,'_classify_renewal_target',
        'if matched_order is not None and order_is_composite(db, matched_order):','if False:')
    yield 'reverse-origin-loss-combined', {'handlers_user.py':combined,'composite/identification.py':no_reverse}, [
        case('test_reverse_bank_service_admission','[owned_composite-cb_my_orders_view-'),
        case('test_direct_reverse_bank_purchase_marker','[composite]')], 'Remove redundant selected/matched-order and shared reverse-origin protections together; NULL-forward same-owner purchase still must block read and checkout'
