"""Deterministic independent mutations of real production admission and shared policy."""
import ast

SOURCES = ['handlers_user.py', 'composite/identification.py']
P11 = 'tests/integration/test_composite_dedicated_'
PREP = P11 + 'preparation.py::test_stored_preparation'
SEL = P11 + 'selectors.py::test_dedicated_selectors'
FUL = P11 + 'fulfillment.py::test_dedicated_stored'
NEW11 = 'tests/integration/test_composite_t052_p11_dedicated_admission.py::'
DEST = 'tests/integration/test_composite_telegram_service_destruction.py::'
NEW12 = 'tests/integration/test_composite_t052_p12_deletion_origins.py::'
PARENT = 'tests/integration/test_composite_telegram_service_and_ai_parent_guards.py::'


def function(text, name):
    found = [n for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def patch(text, node, replacement):
    lines = text.splitlines(keepends=True)
    start = sum(map(len, lines[:node.lineno - 1]))
    end = sum(map(len, lines[:node.end_lineno]))
    # All replacements are whole statements, with one common indentation.
    indent = ' ' * node.col_offset
    return text[:start] + ''.join(indent + l + '\n' for l in replacement.splitlines()) + text[end:]


def change(text, fn, old, new, count=1):
    node = function(text, fn)
    segment = '\n'.join(text.splitlines()[node.lineno-1:node.end_lineno])
    assert segment.count(old) == count, (fn, old, segment.count(old))
    return patch(text, node, segment[node.col_offset:].replace(old, new).replace('\n'+' '*node.col_offset, '\n'))


def request_guard(text, fn):
    n = function(text, fn)
    guards = [x for x in n.body if isinstance(x, ast.If) and 'reseller_request_is_composite' in ast.unparse(x.test)]
    assert len(guards) == 1, fn
    return guards[0]


def variants(base):
    text = base['handlers_user.py']
    names = [('reseller_request_continue','continue'), ('reseller_request_bot_token','token'),
             ('reseller_request_owner_id','owner_self'), ('reseller_request_owner_id_confirmed','selfok'),
             ('reseller_request_owner_confirm_external','externalok'), ('reseller_request_owner_reject_external','externalno')]
    for fn, entry in names:
        guard = request_guard(text, fn)
        yield 'P11-missing-'+entry, 'handlers_user.py', patch(text, guard, 'pass'), [f'{SEL}[request-{entry}]', f'{SEL}[later-{entry}]', f'{PREP}[composite-{entry}]']
        broken = ast.unparse(guard).replace(ast.unparse(guard.test), 'True', 1)
        yield 'P11-overstrict-'+entry, 'handlers_user.py', patch(text, guard, broken), [f'{SEL}[legacy-{entry}]', f'{SEL}[nonfixed-{entry}]', f'{PREP}[None-{entry}]']
    fn = '_finalize_dedicated_bot_reseller'
    guard = request_guard(text, fn)
    yield 'P11-missing-finalizer','handlers_user.py',patch(text,guard,'pass'),[f'{FUL}[composite-single]',f'{FUL}[composite-list]',P11+'request_discriminator.py::test_dedicated_request[request]']
    yield 'P11-overstrict-finalizer','handlers_user.py',patch(text,guard,ast.unparse(guard).replace(ast.unparse(guard.test),'True',1)),[f'{FUL}[legacy-list]',f'{FUL}[None-single]']
    # Preserve behavior except the timing boundary: read input/secret or claim before admission.
    for fn, entry in [('reseller_request_bot_token','token'),('reseller_request_owner_id','owner')]:
        guard = request_guard(text, fn)
        yield 'P11-late-input-'+entry,'handlers_user.py',patch(text,guard,'_ = message.text\n'+ast.unparse(guard)),[NEW11+f'test_composite_refusal_precedes_untrusted_text[primary-{entry}]']
    for fn, entry in [('reseller_request_owner_id_confirmed','selfok'),('reseller_request_owner_confirm_external','externalok'),('_finalize_dedicated_bot_reseller','finalize')]:
        guard = request_guard(text, fn)
        yield 'P11-late-token-'+entry,'handlers_user.py',patch(text,guard,'_ = req["bot_token"]\n'+ast.unparse(guard)),[NEW11+f'test_composite_refusal_precedes_stored_token_read[{entry}]']
    guard = request_guard(text, '_finalize_dedicated_bot_reseller')
    yield 'P11-late-finalizer-claim','handlers_user.py',patch(text,guard,'await asyncio.to_thread(db.claim_reseller_request_finalization, req["id"])\n'+ast.unparse(guard)),[f'{FUL}[composite-single]']
    for fn, entry in [('reseller_request_continue','continue'),('reseller_request_owner_confirm_external','externalok'),('reseller_request_owner_reject_external','externalno')]:
        n=function(text,fn);guard=request_guard(text,fn)
        # Deliberately disclose composite status before authority, without other changes.
        first=next(x for x in n.body if isinstance(x,ast.Assign) and any(isinstance(a,ast.Name) and a.id=='req' for a in x.targets))
        changed=patch(text,first,ast.unparse(first)+'\n'+ast.unparse(guard))
        yield 'P11-authority-disclosure-'+entry,'handlers_user.py',changed,[NEW11+f'test_foreign_dedicated_callback_is_opaque[{entry}]']
    n=function(text,'_finalize_dedicated_bot_reseller')
    claim=next(x for x in n.body if isinstance(x,ast.If) and 'claim_reseller_request_finalization' in ast.unparse(x.test))
    broken=ast.unparse(claim).replace(ast.unparse(claim.test),'('+ast.unparse(claim.test)+') and False',1)
    yield 'P11-repeat-claim-bypass','handlers_user.py',patch(text,claim,broken),[NEW11+'test_dedicated_repeat_does_not_repeat_registration_or_credit']

    for fn, action in [('cb_my_orders_delete_ask','delete_ask'),('cb_my_orders_delete_confirm','delete_confirm')]:
        n=function(text,fn)
        calls=[x for x in ast.walk(n) if isinstance(x,ast.If) and 'service_is_composite' in ast.unparse(x.test)]
        # custom admission is the only service classifier in an if condition;
        # config classification is assigned to is_comp then tested separately.
        assert len(calls)==1
        custom=calls[0]
        yield 'P12-missing-custom-'+action,'handlers_user.py',patch(text,custom,'pass'),[DEST+f'test_composite_destruction_refused_before_effects[{action}-custom-dict]',NEW12+'test_custom_origin_follows_current_owner']
        yield 'P12-overstrict-custom-'+action,'handlers_user.py',patch(text,custom,ast.unparse(custom).replace(ast.unparse(custom.test),'True',1)),[DEST+f'test_legacy_destruction_exact[{action}-custom-None-dict]',PARENT+'test_service_and_ai_bidirectional_numeric_id_collisions[test_vs_comp-delete_confirm]' if action=='delete_confirm' else NEW12+'test_custom_origin_follows_current_owner[True-delete_ask]']
        cfg=next(x for x in ast.walk(n) if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='is_comp')
        yield 'P12-missing-bank-'+action,'handlers_user.py',patch(text,cfg,'pass'),[DEST+f'test_composite_destruction_refused_before_effects[{action}-config-sqlite]',NEW12+'test_bank_reverse_purchase_admission']
        assign=next(x for x in ast.walk(n) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='is_comp' for t in x.targets))
        yield 'P12-overstrict-bank-'+action,'handlers_user.py',patch(text,assign,'is_comp = True'),[NEW12+'test_bank_reverse_purchase_admission',DEST+f'test_legacy_destruction_exact[{action}-config-None-sqlite]']
        order=next(x for x in ast.walk(n) if isinstance(x,ast.Assign) and 'order_is_composite' in ast.unparse(x.value))
        yield 'P12-missing-selected-order-'+action,'handlers_user.py',patch(text,order,'is_comp = False'),[DEST+f'test_composite_destruction_refused_before_effects[{action}-order-dict]']
        hidden=next(x for x in ast.walk(n) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='cfg' for t in x.targets) and 'get_config_by_id' in ast.unparse(x.value))
        yield 'P12-missing-hidden-bank-'+action,'handlers_user.py',patch(text,hidden,'cfg = None'),[NEW12+'test_bank_reverse_purchase_admission[True-order-True-'+action+']']
    # Late publication and deletion boundaries, with valid SQL/transport preconditions.
    n=function(text,'cb_my_orders_delete_ask')
    answer=next(x for x in n.body if isinstance(x,ast.Expr) and 'await call.answer()'==ast.unparse(x))
    early=next(x for x in n.body if isinstance(x,ast.If) and 'item[\'kind\']' in ast.unparse(x.test))
    yield 'P12-late-ask-answer','handlers_user.py',patch(text,early,'await call.answer()\n'+ast.unparse(early)),[DEST+'test_composite_destruction_refused_before_effects[delete_ask-custom-dict]']
    n=function(text,'cb_my_orders_delete_confirm');custom=next(x for x in ast.walk(n) if isinstance(x,ast.If) and 'service_is_composite' in ast.unparse(x.test))
    late=patch(text,custom,'pass')
    n=function(late,'cb_my_orders_delete_confirm')
    delete=next(x for x in ast.walk(n) if isinstance(x,ast.Expr) and 'db.delete_owned_custom_config' in ast.unparse(x))
    yield 'P12-late-custom-remote','handlers_user.py',patch(late,delete,ast.unparse(custom)+'\n'+ast.unparse(delete)),[DEST+'test_composite_destruction_refused_before_effects[delete_confirm-custom-dict]']
    n=function(text,'cb_my_orders_delete_confirm');guard=next(x for x in ast.walk(n) if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='is_comp')
    yield 'P12-late-bank-delete','handlers_user.py',patch(text,guard,'await asyncio.to_thread(db.delete_owned_config, item_id, user_tg_id)\n'+ast.unparse(guard)),[DEST+'test_composite_destruction_refused_before_effects[delete_confirm-config-dict]']
    # Real shared policy mutations scoped to production dedicated/deletion callers.
    s=base['composite/identification.py']
    yield 'shared-ignore-primary','composite/identification.py',change(s,'extract_reseller_supply_product_ids','_add_pid(_row_get(request, "supply_product_id"))','pass'),[f'{PREP}[composite-continue]']
    yield 'shared-ignore-compact-secondary','composite/identification.py',change(s,'extract_reseller_supply_product_ids','_add_pid(item.get("product_id"))','pass'),[f'{SEL}[later-token]']
    yield 'shared-ignore-explicit-request','composite/identification.py',change(s,'reseller_request_is_composite','if row_is_composite(request):','if False:'),[f'{SEL}[request-continue]']
    yield 'shared-ban-nonfixed','composite/identification.py',change(s,'reseller_request_is_composite','if request is None or _row_get(request, "supply_model") != "fixed_product":','if request is None:'),[f'{SEL}[nonfixed-continue]']
    yield 'shared-ignore-reverse-origin','composite/identification.py',change(s,'_config_is_composite','reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)','reverse_orders = []'),[NEW12+'test_bank_reverse_purchase_admission']
    yield 'shared-ignore-current-owner','composite/identification.py',change(s,'_matching_order_is_composite','if _row_get(order, "user_id") != expected_owner_id:','if False:'),[NEW12+'test_custom_origin_follows_current_owner',NEW12+'test_bank_reverse_purchase_admission']
    yield 'shared-wrong-test-product-namespace','composite/identification.py',change(s,'_custom_is_composite','table = "test_config_plans" if source == "test" else "custom_config_products"','table = "custom_config_products"'),[PARENT+'test_service_destruction_and_toggle_custom_parent_composite_refused[delete_confirm-test_plan_active]',PARENT+'test_service_and_ai_bidirectional_numeric_id_collisions[test_vs_comp-delete_confirm]']
