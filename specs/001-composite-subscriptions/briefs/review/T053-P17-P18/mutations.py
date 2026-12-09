"""Deterministic AST-located mutations of the real P17/P18 production guards."""
import ast

SOURCES = ['handlers_user.py', 'ai_support.py']
P17 = 'tests/integration/test_composite_t053_p17_payment_boundaries.py'
P18 = 'tests/integration/test_composite_t053_p18_ai_boundaries.py'
CARDS = 'tests/integration/test_composite_telegram_renewal_cards.py'
INV = 'tests/integration/test_composite_telegram_renewal_invoices.py'
PHONE = 'tests/integration/test_composite_telegram_renewal_phone.py'
RECEIPT = 'tests/integration/test_composite_telegram_renewal_receipt.py'
ACCOUNT = 'tests/integration/test_composite_ai_account_guards.py'
PARENT = 'tests/integration/test_composite_ai_parent_resolution_guards.py'
CATALOG = 'tests/integration/test_composite_ai_catalog_guards.py'
COUNTRY = 'tests/integration/test_composite_ai_country_guards.py'
TRIAL = 'tests/integration/test_composite_ai_trial_guards.py'
STOCK = 'tests/integration/test_composite_ai_stock_retrieval_guards.py'
DISC = 'tests/integration/test_composite_ai_disclosure_dispatch.py'


def function(s, name):
    found = [n for n in ast.walk(ast.parse(s)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def statement(s, node, replacement=''):
    lines = s.splitlines(keepends=True)
    return ''.join(lines[:node.lineno-1]) + replacement + ''.join(lines[node.end_lineno:])


def expression(s, node, replacement):
    lines = s.splitlines(keepends=True)
    begin = sum(map(len, lines[:node.lineno-1])) + node.col_offset
    end = sum(map(len, lines[:node.end_lineno-1])) + node.end_col_offset
    return s[:begin] + replacement + s[end:]


def call(node, name):
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Await) and isinstance(node.value.value, ast.Call) and isinstance(node.value.value.func, ast.Name) and node.value.value.func.id == name


def move(s, nodes, after):
    lines = s.splitlines(keepends=True)
    text = ''.join(''.join(lines[n.lineno-1:n.end_lineno]) for n in nodes)
    changes = [(n.lineno-1, n.end_lineno, '') for n in nodes] + [(after.end_lineno, after.end_lineno, text)]
    for a, b, replacement in sorted(changes, reverse=True):
        lines[a:b] = [replacement]
    return ''.join(lines)


def variants(base):
    hs, ai = base['handlers_user.py'], base['ai_support.py']
    def result(name, path, code, tests, rule):
        assert code != base[path], name
        ast.parse(code)
        return name, {path: code}, tests, rule

    entries = [('card2card','cb_pay_card2card_renewal',CARDS+'::test_manual_composite_addon_before_details'),
               ('card_auto','cb_pay_card_auto_renewal',CARDS+'::test_auto_composite_renewal_before_reservation')]
    entries += [(x,'cb_pay_'+x+'_renewal',INV+'::test_composite_before_renewal_invoice') for x in ['crypto','abangateway','blupal','noapay']]
    entries += [('customgw','cb_pay_customgw_renewal',PHONE+'::test_composite_before_phone_invoice'),('phone','receive_customgw_phone_renewal',PHONE+'::test_composite_before_phone_invoice'),('receipt','receive_renewal_receipt',RECEIPT+'::test_contextless_composite_receipt_before_effects')]
    for short, name, projected in entries:
        fn = function(hs, name)
        group = next((n for n in fn.body if isinstance(n, ast.If) and 'renewal_mode' in ast.unparse(n.test)), None) if short == 'card2card' else None
        body = group.body if group else fn.body
        guards = [n for n in body if call(n,'_require_non_composite_order') or call(n,'_require_non_composite_renewal_service')]
        assert len(guards) == 2, name
        nodes = [group] if group else guards
        removed = hs
        for n in sorted(nodes,key=lambda n:n.lineno,reverse=True): removed = statement(removed,n)
        yield result('P17-'+short+'-missing-both','handlers_user.py',removed,[P17+'::test_reverse_bank_continuation[composite-'+short+']'], 'Independent caller must reject before all effects, including same-owner NULL-forward reverse origins')
        for index, which in [(0,'order'),(1,'projected-target')]:
            yield result('P17-'+short+'-missing-'+which,'handlers_user.py',statement(hs,guards[index]),[projected], 'Explicit renewal order and independently projected/typed service context each require admission')
        if short == 'receipt':
            after = next(n for n in fn.body if isinstance(n,ast.Assign) and '_receipt_payload' in ast.unparse(n))
            tests = [P17+'::test_receipt_refused_before_media_access']
        elif short == 'phone':
            after = next(n for n in fn.body if isinstance(n,ast.Expr) and 'state.set_state(' in ast.unparse(n))
            tests = [P17+'::test_reverse_bank_continuation[composite-phone]']
        else:
            after = next(n for n in fn.body if n.lineno > guards[-1].end_lineno and isinstance(n,ast.Expr) and 'call.answer(' in ast.unparse(n))
            tests = [P17+'::test_reverse_bank_continuation[composite-'+short+']']
        yield result('P17-'+short+'-late','handlers_user.py',move(hs,nodes,after),tests,'Guard precedes callback, phone FSM transition, and receipt media access')
        indent = ' '*guards[0].col_offset
        yield result('P17-'+short+'-reject-legacy','handlers_user.py',statement(hs,guards[0],indent+'raise ValueError("composite_unsupported")\n'),[P17+'::test_reverse_bank_continuation[legacy-'+short+']'],'Valid ordinary legacy continuation remains allowed')
    manual=function(hs,'cb_pay_card2card_renewal')
    group=next(n for n in manual.body if isinstance(n,ast.If) and 'renewal_mode' in ast.unparse(n.test))
    lines=hs.splitlines(keepends=True)
    body=''.join(line[4:] for line in lines[group.body[0].lineno-1:group.end_lineno])
    yield result('P17-manual-full-overstrict','handlers_user.py',statement(hs,group,body),[CARDS+'::test_manual_full_composite_target_details_allowed',CARDS+'::test_manual_full_renewal_details_allowed'],'FR-005/FR-014 accepted full-renewal manual details exception')

    # AI independent guards: missing, late and over-strict.
    account=function(ai,'_tool_check_account_status')
    node=next(n for n in account.body if isinstance(n,ast.If) and ast.unparse(n.test)=='has_composite')
    yield result('P18-account-missing','ai_support.py',statement(ai,node),[ACCOUNT+'::test_composite_ai_account_refused_before_external_reads',P18+'::test_ai_real_origin_preflight[composite-custom_origin-check_account_status]'],'Account refusal before all external reads and payload construction')
    after=next(n for n in account.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Await) for x in ast.walk(n)) and 'gather' in ast.unparse(n))
    yield result('P18-account-late','ai_support.py',move(ai,[node],after),[ACCOUNT+'::test_composite_ai_account_refused_before_external_reads'],'Preflight all owned records before any legacy/composite coroutine starts')
    yield result('P18-account-overstrict','ai_support.py',expression(ai,node.test,'True'),[ACCOUNT+'::test_legacy_ai_account_exact'],'Legacy response and external summary contract remain allowed')
    assignment=next(n for n in ast.walk(account) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='has_composite' for t in n.targets))
    assert isinstance(assignment.value,ast.BoolOp) and len(assignment.value.values)==3
    for index,label in enumerate(['pending','stock','custom']):
        yield result('P18-account-omit-'+label,'ai_support.py',expression(ai,assignment.value.values[index],'False'),[ACCOUNT+'::test_composite_ai_account_refused_before_external_reads'],'All pending, stock and custom contexts must be preflighted')
    sku=function(ai,'_pending_renewal_product_is_composite')
    yield result('P18-account-omit-selected-renewal-sku','ai_support.py',statement(ai,sku,'def _pending_renewal_product_is_composite(db, order):\n    return False\n'),[PARENT+'::test_ai_account_status_parent_composite_refused[pending_renewal_full_product]'],'Pending full-renewal SKU independently admits composite even with legacy target')
    refusal=node.body[0]
    yield result('P18-account-secret-debug','ai_support.py',statement(ai,refusal,' '*refusal.col_offset+'return {"ok": False, "reason": "composite_unsupported", "debug": str(custom_configs)}\n'),[ACCOUNT+'::test_composite_ai_account_refused_before_external_reads'],'Sanitized refusal does not disclose subscription secret canaries')

    table=[('_tool_list_products',CATALOG+'::test_composite_ai_catalog_refused','tests/integration/test_composite_ai_catalog_legacy.py::test_legacy_ai_catalog_exact'),
           ('_tool_show_purchase_options',CATALOG+'::test_composite_ai_catalog_refused',CATALOG+'::test_selected_legacy_ai_option_with_unrelated_composite'),
           ('_tool_request_test_config',TRIAL+'::test_composite_ai_trial_refused',TRIAL+'::test_legacy_ai_trial_eligibility_preserved'),
           ('_tool_get_server_countries',COUNTRY+'::test_composite_ai_country_discovery_refused',COUNTRY+'::test_legacy_ai_country_discovery_exact'),
           ('_tool_request_service_qr',STOCK+'::test_composite_ai_stock_retrieval_refused',STOCK+'::test_legacy_ai_stock_retrieval_preserved'),
           ('_tool_request_individual_configs',STOCK+'::test_composite_ai_stock_retrieval_refused',STOCK+'::test_legacy_ai_stock_retrieval_preserved')]
    for name,neg,pos in table:
        fn=function(ai,name)
        nodes=[n for n in ast.walk(fn) if isinstance(n,ast.If) and ('row_is_composite' in ast.unparse(n.test) or '_service_target_is_composite' in ast.unparse(n.test))]
        assert len(nodes)==1,(name,len(nodes))
        guard=nodes[0];short=name.removeprefix('_tool_')
        yield result('P18-'+short+'-missing','ai_support.py',statement(ai,guard),[neg],'Independent AI tool refuses unsupported composite discovery/retrieval')
        yield result('P18-'+short+'-overstrict','ai_support.py',expression(ai,guard.test,'True'),[pos],'Valid legacy/missing-marker inputs and isolated siblings remain supported')
        if name in ['_tool_request_service_qr','_tool_request_individual_configs']:
            after=next(n for n in fn.body if isinstance(n,ast.If) and n.lineno>guard.end_lineno)
            yield result('P18-'+short+'-late','ai_support.py',move(ai,[guard],after),[P18+'::test_composite_empty_link_precedes_link_validation'],'Composite admission precedes empty/native link validation')
        if name=='_tool_list_products':
            read=next(n for n in fn.body if isinstance(n,ast.FunctionDef))
            after=next(n for n in read.body if isinstance(n,ast.For))
            yield result('P18-catalog-late-stock','ai_support.py',move(ai,[guard],after),[CATALOG+'::test_composite_ai_catalog_refused'],'No stock count before complete visible catalog preflight')
            txt=ast.get_source_segment(ai,guard.test);assert txt.count('in cat_products')==1
            yield result('P18-catalog-first-category-only','ai_support.py',expression(ai,guard.test,txt.replace('in cat_products','in cat_products[:1]')),[P18+'::test_catalog_preflights_later_category_before_stock'],'Later categories must preflight before first-category stock reads')
        if name=='_tool_get_server_countries':
            yield result('P18-country-unrelated-composite','ai_support.py',expression(ai,guard.test,'any(row_is_composite(p) for p in products)'),[COUNTRY+'::test_isolated_composite_ai_country_discovery'],'Inactive/noncustom/mirrored server products must remain isolated')
    helper=function(ai,'_service_target_is_composite')
    for kind in ['custom','config']:
        node=next(n for n in helper.body if isinstance(n,ast.If) and ast.unparse(n.test)=="kind == '"+kind+"'")
        yield result('P18-target-omit-'+kind,'ai_support.py',statement(ai,node),[P18+'::test_ai_real_origin_preflight[composite-'+('custom_origin' if kind=='custom' else 'bank_reverse')+'-request_service_qr]'],'Typed custom and bank target origins are independently relevant')
    # Bypass the selected projected stock order while retaining raw service classification.
    selected=next(n for n in ast.walk(helper) if isinstance(n,ast.If) and 'selected_order is not None' in ast.unparse(n.test))
    yield result('P18-target-omit-projected-order','ai_support.py',statement(ai,selected),[STOCK+'::test_composite_ai_stock_retrieval_refused'],'Selected owned projected order markers cannot be lost')
    for name in ['_ai_send_service_qr','_ai_send_individual_configs']:
        fn=function(hs,name);guard=next(n for n in fn.body if call(n,'_require_non_composite_my_orders_item'))
        yield result('P18-'+name+'-missing','handlers_user.py',statement(hs,guard),[DISC+'::test_ai_disclosure_dispatch'],'Independent Telegram AI dispatch must guard before QR/HTTP/disclosure')
        after=next(n for n in fn.body if (isinstance(n,ast.Assign) and 'build_qr_bytes' in ast.unparse(n)) or isinstance(n,ast.Try))
        yield result('P18-'+name+'-late','handlers_user.py',move(hs,[guard],after),[DISC+'::test_ai_disclosure_dispatch'],'Late refusal after QR/HTTP remains unsafe')
        yield result('P18-'+name+'-overstrict','handlers_user.py',statement(hs,guard,' '*guard.col_offset+'raise ValueError("composite_unsupported")\n'),[DISC+'::test_ai_disclosure_dispatch'],'Legacy Telegram AI disclosure stays available')
