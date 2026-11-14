"""Isolate each fault boundary rather than credit an earlier broad kill."""
from variants import SOURCES,change,once,variants as primary

def variants(web):
    _,ref=next(primary(web));yield 'reference',ref
    yield 'swallow_compute_only',change(ref,'api_custom_gateway_return',lambda s:once(s,'except custom_gateway_payment.CustomGatewayPaymentError:','except (custom_gateway_payment.CustomGatewayPaymentError, RuntimeError):'))
    line='        data = await _http_request(req.get("method", "POST"), url, headers, body_type, body)'
    yield 'swallow_remote_only',change(ref,'verify',lambda s:s) if False else change_nested(ref,line)
    line='    await _complete_generic_gateway_payment(db, tenant, invoice)'
    yield 'swallow_generic_helper_only',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        pass'))
    line='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")'
    yield 'swallow_status_only',change(ref,'_complete_custom_gateway_payment',lambda s:once(s,line,'    try:\n    '+line+'\n    except RuntimeError:\n        return'))

def change_nested(ref,line):
    # GenericGateway resides in payment_engine.py, not server.py. Instead isolate
    # the caller's verify await block inside the existing outer PaymentEngineError catch.
    b='''            result = await gw.verify(
                amount=verify_amount, amount_toman=invoice["amount_toman"],
                order_id=invoice["txn_id"], gateway_ref=invoice["gateway_ref"] or "",
                query=query, tenant_id=tenant.tenant_id or "main",
            )'''
    a='            try:\n'+''.join('    '+x+'\n' for x in b.splitlines())+'            except RuntimeError:\n                result = {"success": False}'
    return change(ref,'api_custom_gateway_return',lambda s:once(s,b,a))
