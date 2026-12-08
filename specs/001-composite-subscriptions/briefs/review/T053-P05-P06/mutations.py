"""Deterministic rule edits to real receipt/invoice guards and shared classifiers."""
import ast
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
SOURCES=['miniapp/server.py','composite/identification.py']
SERVER,IDENT=SOURCES


def function(source,name,old,new):
    node=next(n for n in ast.parse(source).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    lines=source.splitlines(True);part=''.join(lines[node.lineno-1:node.end_lineno])
    assert part.count(old)==1,(name,old,part.count(old))
    return ''.join(lines[:node.lineno-1])+part.replace(old,new,1)+''.join(lines[node.end_lineno:])


def select(file,name,*contains):
    ids=json.loads((HERE/'review-test-nodeids.json').read_text())
    rows=[n for n in ids if n.startswith('tests/integration/'+file+'.py::'+name) and all(c in n for c in contains)]
    assert rows,(file,name,contains)
    return rows


def variants(baseline):
    s,i=baseline[SERVER],baseline[IDENT]
    receipt=lambda *x:select('test_composite_t053_p05_receipt_origins','test_signed_receipt_origin_admission',*x)
    edge=lambda *x:select('test_composite_t053_p05_receipt_origins','test_signed_receipt_validation_and_recheck',*x)
    inv=lambda *x:select('test_composite_t053_p06_invoice_origins','test_signed_invoice_origin_admission',*x)
    typed=lambda *x:select('test_composite_typed_order_receipt_delivery','test_miniapp_order_receipt_typed_associations_composite_refused',*x)
    control=lambda *x:select('test_composite_typed_order_receipt_delivery','test_miniapp_order_receipt_typed_controls_and_nondisclosure',*x)
    signed=lambda *x:select('test_composite_selected_signed_invoices','test_selected_signed_invoice',*x)
    predicate='order and order["user_id"] == tg_id and order_is_composite(db, order)'
    for surface,helper,tests in [
        ('receipt','_select_legacy_order_receipt_target',receipt('origin_order-bank_reverse')),
        ('invoice','_select_legacy_order_invoice_target',inv('crypto-bank_reverse-origin_order')),
    ]:
        yield surface+'-missing-guard',SERVER,function(s,helper,predicate,'False'),tests
        legacy=receipt('legacy-bank_reverse') if surface=='receipt' else inv('crypto-bank_reverse-legacy')
        yield surface+'-overstrict-legacy',SERVER,function(s,helper,predicate,'order and order["user_id"] == tg_id'),legacy
        foreign=receipt('foreign_request-bank_reverse') if surface=='receipt' else inv('crypto-bank_reverse-foreign_request')
        yield surface+'-ignore-selected-owner',SERVER,function(s,helper,predicate,'order and order_is_composite(db, order)'),foreign
    line='    _select_legacy_order_receipt_target(db, order_id, tg_user["id"])'
    yield 'receipt-missing-preauth-admission',SERVER,function(s,'_require_order_receipt_user',line,'    pass  # omitted pre-auth admission'),receipt('origin_order-bank_reverse')
    yield 'receipt-late-auth',SERVER,function(s,'_require_order_receipt_user',line+'\n    return _persist_verified_user(tenant, tg_user)','    auth = _persist_verified_user(tenant, tg_user)\n'+line+'\n    return auth'),receipt('origin_order-bank_reverse')
    early=function(s,'_require_order_receipt_user','def _require_order_receipt_user(\n','async def _require_order_receipt_user(\n    request: Request,\n')
    early=function(early,'_require_order_receipt_user','    tg_user, db, tenant = identity','    await request.form()\n    tg_user, db, tenant = identity')
    yield 'receipt-multipart-before-admission',SERVER,early,receipt('origin_order-bank_reverse')+receipt('bad_signature-bank_reverse')
    yield 'receipt-missing-postread-recheck',SERVER,function(s,'api_order_receipt','        order = _require_legacy_pending_card_order(db, order_id, tg_id)\n\n        user =','        order = db.get_order(order_id)\n\n        user ='),edge('origin_during_read')
    yield 'receipt-lost-save',SERVER,function(s,'api_order_receipt','            db.set_order_receipt(order_id, sent_file_id)','            pass  # lost receipt persistence'),receipt('legacy-bank_reverse')
    line='    _select_legacy_order_invoice_target(db, order_id, tg_user["id"])'
    yield 'invoice-late-auth-membership',SERVER,function(s,'_require_order_invoice_user',line+'\n    return await _finalize_joined_user(tg_user, tenant)','    auth = await _finalize_joined_user(tg_user, tenant)\n'+line+'\n    return auth'),inv('crypto-bank_reverse-origin_order')
    handlers={'crypto':'api_order_crypto_invoice','abangateway':'api_order_abangateway_invoice','blupal':'api_order_blupal_invoice','noapay':'api_order_noapay_invoice','extra':'api_order_extra_gateway_invoice','custom':'api_order_custom_gateway_invoice','card_auto':'api_order_card_auto_invoice'}
    for key,name in handlers.items():
        yield 'invoice-'+key+'-missing-preauth-dependency',SERVER,function(s,name,'Depends(_require_order_invoice_user)','Depends(require_joined)'),inv(key+'-bank_reverse-origin_order')
        yield 'invoice-'+key+'-missing-postmembership-recheck',SERVER,function(s,name,'order = _select_legacy_order_invoice_target(db, order_id, tg_id)','order = db.get_order(order_id)'),inv(key+'-bank_reverse-origin_during_membership')
    yield 'invoice-missing-method-validation',SERVER,function(s,'_require_legacy_pending_invoice_order','    _require_payment_method_allowed(db, order["final_price"], method_key, order["product_id"], order=order)','    pass  # omitted payment eligibility'),signed('card_auto-legacy')
    yield 'invoice-missing-ownership-validation',SERVER,function(s,'_require_legacy_pending_invoice_order','if not order or order["user_id"] != tg_id:','if not order:'),inv('crypto-bank_reverse-foreign_request')
    # Shared real classifier dependency rules, exercised through signed routes.
    yield 'classifier-ignore-order-marker',IDENT,function(i,'_order_is_composite','if row_is_composite(order):','if False:'),receipt('origin_order-custom')+inv('crypto-bank_reverse-origin_order')
    yield 'classifier-ignore-custom-purchase-product',IDENT,function(i,'_order_is_composite','        return row_is_composite(\n            _fetch_by_id(db, conn, "custom_config_products", custom_product_id)\n        )','        return False'),typed('custom_product')
    yield 'classifier-ignore-origin-stock-product',IDENT,function(i,'_order_is_composite','return row_is_composite(_fetch_by_id(db, conn, "products", product_id))','return False'),receipt('origin_product-bank_reverse')+inv('crypto-bank_reverse-origin_product')
    yield 'classifier-ignore-renewal-target',IDENT,function(i,'_order_is_composite','if _row_get(order, "is_renewal"):','if False:'),typed('renewal_custom_row')+inv('crypto-bank_reverse-origin_order')
    yield 'classifier-ignore-custom-origin',IDENT,function(i,'_custom_is_composite','order_id = _row_get(service, "order_id")','order_id = None'),receipt('origin_order-custom')+receipt('origin_product-test')+inv('crypto-custom-origin_order')
    yield 'classifier-ignore-forward-bank-origin',IDENT,function(i,'_config_is_composite','order_id = _row_get(service, "order_id")','order_id = None'),receipt('origin_order-bank_forward')+inv('crypto-bank_forward-origin_product')
    yield 'classifier-ignore-reverse-bank-origin',IDENT,function(i,'_config_is_composite','reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)','reverse_orders = []'),receipt('origin_order-bank_reverse')+inv('crypto-bank_reverse-origin_product')
    yield 'classifier-foreign-origin-taints-owned',IDENT,function(i,'_matching_order_is_composite','if _row_get(order, "user_id") != expected_owner_id:','if False:'),receipt('foreign_origin-bank_reverse')+inv('crypto-custom-foreign_origin')
    yield 'classifier-test-uses-custom-namespace',IDENT,function(i,'_custom_is_composite','table = "test_config_plans" if source == "test" else "custom_config_products"','table = "custom_config_products"'),typed('renewal_custom_test_plan')
    yield 'classifier-custom-purchase-uses-catalog-namespace',IDENT,function(i,'_order_is_composite','_fetch_by_id(db, conn, "custom_config_products", custom_product_id)','_fetch_by_id(db, conn, "products", custom_product_id)'),control('custom_product_collision_with_composite_catalog')
    yield 'classifier-native-absent-kind-rejected',IDENT,function(i,'row_is_composite','service_kind = _row_get(row, "service_kind")','service_kind = _row_get(row, "service_kind", COMPOSITE_SERVICE_KIND)'),receipt('premigration-bank_reverse')+inv('crypto-bank_reverse-premigration')
    yield 'classifier-null-product-rejected',IDENT,function(i,'_order_is_composite','if not custom_product_id:\n            return False','if not custom_product_id:\n            return True'),signed('crypto-null_product')
