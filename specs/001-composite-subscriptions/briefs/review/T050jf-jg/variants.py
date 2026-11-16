"""Independent topup FSM mutations; each starts at unchanged production source."""
SOURCES=['handlers_user.py']
def variants(source):
    yield 'reference',source
    start=source.index('    async def receive_topup_receipt(');end=source.index('    @router.message(WalletTopup.waiting_receipt)',start)
    body=source[start:end]
    changes=[
      ('amount_guard','if not amount:','if amount is None:'),
      ('owner','db.create_topup, message.from_user.id, amount','db.create_topup, 5102, amount'),
      ('amount','db.create_topup, message.from_user.id, amount','db.create_topup, message.from_user.id, amount + 1'),
      ('media_guard','if not file_id:','if False:'),
      ('receipt_id','db.set_topup_receipt, topup_id, file_id, receipt_type','db.set_topup_receipt, topup_id+1, file_id, receipt_type'),
      ('receipt_file','db.set_topup_receipt, topup_id, file_id, receipt_type','db.set_topup_receipt, topup_id, "wrong", receipt_type'),
      ('receipt_type','db.set_topup_receipt, topup_id, file_id, receipt_type','db.set_topup_receipt, topup_id, file_id, "photo"'),
      ('caption_amount','f"💰 مبلغ: {amount:,} تومان"','f"💰 مبلغ: {amount+1:,} تومان"'),
      ('caption_owner','f"🆔 آیدی عددی: {message.from_user.id}\\n"','f"🆔 آیدی عددی: 5102\\n"'),
      ('fanout','for admin_id in (await asyncio.to_thread(db.list_admins)):','for admin_id in (await asyncio.to_thread(db.list_admins))[:1]:'),
      ('send_recipient','bot, aid, file_id, receipt_type, caption','bot, 9003, file_id, receipt_type, caption'),
      ('send_file','bot, aid, file_id, receipt_type, caption','bot, aid, "wrong", receipt_type, caption'),
      ('admin_id','db.set_topup_admin_message, topup_id, admin_id, sent.message_id','db.set_topup_admin_message, topup_id+1, admin_id, sent.message_id'),
      ('admin_recipient','db.set_topup_admin_message, topup_id, admin_id, sent.message_id','db.set_topup_admin_message, topup_id, 9003, sent.message_id'),
      ('admin_message','db.set_topup_admin_message, topup_id, admin_id, sent.message_id','db.set_topup_admin_message, topup_id, admin_id, sent.message_id+1'),
      ('success_text','✅ درخواست شارژ کیف پول شما برای بررسی ارسال شد.','WRONG'),
      ('state_clear','        await state.clear()\n\n','        pass\n\n'),
      ('clear_early','        topup_id = (await asyncio.to_thread','        await state.clear()\n        topup_id = (await asyncio.to_thread'),
      ('skip_inline','        await _send_inline_main_menu(message, message.from_user.id)','        pass'),
    ]
    for name,old,new in changes:
        assert body.count(old)==1,(name,body.count(old))
        yield name,source[:start]+body.replace(old,new)+source[end:]
    old='return message.photo[-1].file_id, "photo"';assert source.count(old)==1
    yield 'photo_precedence',source.replace(old,'return message.photo[0].file_id, "photo"')
    old='return message.document.file_id, "document"';assert source.count(old)==1
    yield 'document_type',source.replace(old,'return message.document.file_id, "photo"')
    # Delaying the real receipt commit must be detected inside the transport.
    line='        (await asyncio.to_thread(db.set_topup_receipt, topup_id, file_id, receipt_type))\n'
    anchor='        await message.answer(\n            "✅ درخواست شارژ'
    assert body.count(line)==1 and body.count(anchor)==1
    yield 'notify_before_persist',source[:start]+body.replace(line,'').replace(anchor,line+anchor)+source[end:]
