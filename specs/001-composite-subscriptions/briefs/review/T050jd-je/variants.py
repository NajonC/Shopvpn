"""Independent actual inline order caller/helper mutations; reference has only caller guard."""
import ast
SOURCES=['handlers_user.py']
def change(source,name,fn):
    tree=ast.parse(source);node=next(n for n in ast.walk(tree) if isinstance(n,(ast.AsyncFunctionDef,ast.FunctionDef)) and n.name==name)
    lines=source.splitlines(keepends=True);body=''.join(lines[node.lineno-1:node.end_lineno]);new=fn(body);assert new!=body
    return ''.join(lines[:node.lineno-1])+new+''.join(lines[node.end_lineno:])
def once(s,b,a):assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def reference(source):
    return change(source,'reseller_request_receipt_catch',lambda s:once(s,'        if order:\n','        if order and "service_kind" in order.keys() and order["service_kind"] == "composite":\n            raise ValueError("composite_unsupported")\n        if order:\n'))
def callerpart(s,fn):
    start=s.index('        if order and');end=s.index('        # هیچ سفارش/درخواست',start)
    return s[:start]+fn(s[start:end])+s[end:]
def ordinary(s,fn):
    start=s.index('        product =');return s[:start]+fn(s[start:])
def variants(original):
    source=reference(original);yield 'reference',source
    guard='        if order and "service_kind" in order.keys() and order["service_kind"] == "composite":\n            raise ValueError("composite_unsupported")\n'
    yield 'missing_caller_association_guard',source.replace(guard,'')
    edits=[
      ('skip_receipt','(await asyncio.to_thread(db.set_order_receipt, order["id"], file_id, receipt_type))','None'),
      ('wrong_order','db.set_order_receipt, order["id"], file_id','db.set_order_receipt, order["id"]+1, file_id'),
      ('wrong_file','db.set_order_receipt, order["id"], file_id','db.set_order_receipt, order["id"], "wrong-file"'),
      ('wrong_type','db.set_order_receipt, order["id"], file_id, receipt_type','db.set_order_receipt, order["id"], file_id, "wrong-type"'),
      ('notify_wrong_order','bot, order["id"], receipt_file_id','bot, order["id"]+1, receipt_file_id'),
      ('notify_wrong_file','receipt_file_id=file_id','receipt_file_id="wrong-file"'),
      ('wrong_success','✅ رسید شما برای بررسی ارسال شد. پس از تایید ادمین، کانفیگ برای شما ارسال خواهد شد.','wrong-success'),
      ('wrong_error','⚠️ در ثبت رسید شما خطایی رخ داد. لطفاً دوباره تلاش کنید یا با پشتیبانی تماس بگیرید.','wrong-error'),
      ('skip_inline','await _send_inline_main_menu(message, message.from_user.id)','None'),
    ]
    for name,b,a in edits:yield name,change(source,'reseller_request_receipt_catch',lambda s,b=b,a=a:callerpart(s,lambda part:once(part,b,a)))
    for name,b,a in [
      ('wrong_owner','db.get_latest_pending_order_awaiting_receipt, message.from_user.id','db.get_latest_pending_order_awaiting_receipt, message.from_user.id+1'),
      ('fsm_bypass','if current_state:','if False:'),
      ('lookup_error_escapes','log.exception("خطا در جست‌وجوی سفارش pending برای fallback رسید کاربر %s", message.from_user.id)','raise'),
    ]:yield name,change(source,'reseller_request_receipt_catch',lambda s,b=b,a=a:once(s,b,a))
    # Save ordering: execute the notification before the receipt UPDATE.
    save='                (await asyncio.to_thread(db.set_order_receipt, order["id"], file_id, receipt_type))\n'
    notify='                await _notify_admins_of_order(\n                    bot, order["id"], receipt_file_id=file_id, receipt_type=receipt_type\n                )'
    yield 'notify_before_persist',change(source,'reseller_request_receipt_catch',lambda s:once(s,save+notify,notify+'\n'+save.rstrip()))
    # Post-persist compensation is deliberately absent in current legacy behavior.
    before='            except Exception:\n                log.exception('
    after='            except Exception:\n                with db._get_conn() as conn:\n                    conn.execute("UPDATE orders SET receipt_file_id=NULL,receipt_type=NULL WHERE id=?", (order["id"],))\n                log.exception('
    yield 'undo_stored_receipt_on_failure',change(source,'reseller_request_receipt_catch',lambda s:callerpart(s,lambda part:once(part,before,after)))
    for name,b,a in [
      ('skip_admins','for admin_id in (await asyncio.to_thread(db.list_admins)):','for admin_id in []:'),
      ('wrong_admin','bot, aid, receipt_file_id','bot, aid+1, receipt_file_id'),
      ('wrong_caption_price',"{order['base_price']:,}","{order['base_price']+1:,}"),
      ('wrong_product','db.get_product, order["product_id"]','db.get_product, order["product_id"]+1'),
      ('skip_admin_message','(await asyncio.to_thread(db.set_order_admin_message, order_id, admin_id, sent.message_id))','None'),
      ('wrong_saved_admin','db.set_order_admin_message, order_id, admin_id, sent.message_id','db.set_order_admin_message, order_id, admin_id+1, sent.message_id'),
      ('wrong_saved_message','admin_id, sent.message_id','admin_id, sent.message_id+1'),
      ('stop_first_admin','if sent:\n','if sent:\n                break\n'),
    ]:yield name,change(source,'_notify_admins_of_order',lambda s,b=b,a=a:ordinary(s,lambda part:once(part,b,a)))
    for name,b,a in [('smaller_photo','return message.photo[-1].file_id, "photo"','return message.photo[0].file_id, "photo"'),('document_as_photo','return message.document.file_id, "document"','return message.document.file_id, "photo"')]:yield name,once(source,b,a)
