"""Independent inline fallback caller mutations, real helper boundaries retained."""
import ast
SOURCES=['handlers_user.py']
def variants(source):
    tree=ast.parse(source);fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='reseller_request_receipt_catch')
    lines=source.splitlines(keepends=True);body=''.join(lines[fn.lineno-1:fn.end_lineno])
    start=body.index('        try:\n            topup =');topup=body[start:]
    yield 'reference',source
    edits=[
        ('wrong_owner','db.get_latest_pending_topup_awaiting_receipt, message.from_user.id','db.get_latest_pending_topup_awaiting_receipt, message.from_user.id+1'),
        ('skip_receipt','(await asyncio.to_thread(db.set_topup_receipt, topup["id"], file_id, receipt_type))','None'),
        ('wrong_topup','db.set_topup_receipt, topup["id"], file_id','db.set_topup_receipt, topup["id"]+1, file_id'),
        ('wrong_file','topup["id"], file_id, receipt_type','topup["id"], "wrong-file", receipt_type'),
        ('wrong_type','db.set_topup_receipt, topup["id"], file_id, receipt_type','db.set_topup_receipt, topup["id"], file_id, "wrong-type"'),
        ('skip_admins','for admin_id in (await asyncio.to_thread(db.list_admins)):','for admin_id in []:'),
        ('wrong_admin','bot, aid, file_id, receipt_type, caption','bot, aid+1, file_id, receipt_type, caption'),
        ('wrong_caption',"{topup['amount']:,}","{topup['amount']+1:,}"),
        ('wrong_caption_user','{message.from_user.id}','{message.from_user.id+1}'),
        ('skip_admin_message','(await asyncio.to_thread(db.set_topup_admin_message, topup["id"], admin_id, sent.message_id))','None'),
        ('wrong_saved_admin','db.set_topup_admin_message, topup["id"], admin_id, sent.message_id','db.set_topup_admin_message, topup["id"], admin_id+1, sent.message_id'),
        ('wrong_saved_message','admin_id, sent.message_id','admin_id, sent.message_id+1'),
        ('stop_after_first_admin','if sent:\n','if sent:\n                        break\n'),
        ('wrong_error','⚠️ در ثبت رسید شما خطایی رخ داد. لطفاً دوباره تلاش کنید یا با پشتیبانی تماس بگیرید.','wrong-error'),
        ('wrong_success','✅ درخواست شارژ کیف پول شما برای بررسی ارسال شد. پس از تایید ادمین، مبلغ به کیف پول شما اضافه می‌شود.','wrong-success'),
        ('missing_inline','await _send_inline_main_menu(message, message.from_user.id)\n            return','None\n            return'),
        ('lookup_fault_escapes','log.exception("خطا در جست‌وجوی شارژ کیف‌پول pending برای fallback رسید کاربر %s", message.from_user.id)','raise'),
        ('persist_fault_swallowed','await message.answer(\n                    "⚠️','return\n                await message.answer(\n                    "⚠️'),
        ('credit_before_delivery','user_row = (await asyncio.to_thread(db.get_user, message.from_user.id))','await asyncio.to_thread(db.add_wallet_credit, message.from_user.id, topup["amount"])\n                user_row = (await asyncio.to_thread(db.get_user, message.from_user.id))'),
    ]
    for name,old,new in edits:
        assert topup.count(old)==1,(name,topup.count(old))
        changed=body[:start]+topup.replace(old,new);mut=''.join(lines[:fn.lineno-1])+changed+''.join(lines[fn.end_lineno:]);ast.parse(mut);yield name,mut
    for name,old,new in [('fsm_bypass','if current_state:','if False:'),('order_lookup_skipped','db.get_latest_pending_order_awaiting_receipt, message.from_user.id','db.get_latest_pending_topup_awaiting_receipt, message.from_user.id')]:
        assert body.count(old)==1
        yield name,''.join(lines[:fn.lineno-1])+body.replace(old,new)+''.join(lines[fn.end_lineno:])
    # Receipt extraction helper is a separate nested function, exercised through actual caller.
    for name,old,new in [('smaller_photo','return message.photo[-1].file_id, "photo"','return message.photo[0].file_id, "photo"'),('document_as_photo','return message.document.file_id, "document"','return message.document.file_id, "photo"')]:
        assert source.count(old)==1
        yield name,source.replace(old,new)
    old='        file_id, receipt_type = _receipt_payload(message)\n        if not file_id:\n            return'
    assert body.count(old)==1
    yield 'missing_media_guard',''.join(lines[:fn.lineno-1])+body.replace(old,'        file_id, receipt_type = _receipt_payload(message)')+''.join(lines[fn.end_lineno:])
