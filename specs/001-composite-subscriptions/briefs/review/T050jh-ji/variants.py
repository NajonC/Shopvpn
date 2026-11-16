"""Minimal contextless composite FSM refusal reference and independent mutations."""
SOURCES=['handlers_user.py']
def variants(source):
    start=source.index('    async def receive_receipt(');end=source.index('    @router.message(BuyFlow.waiting_receipt)',start);body=source[start:end]
    anchor='        file_id, receipt_type = _receipt_payload(message)'
    guard='''        if 'service_kind' in order.keys() and order['service_kind'] == 'composite':
            raise ValueError('composite_unsupported')

'''
    assert body.count(anchor)==1
    ref=body.replace(anchor,guard+anchor);reference=source[:start]+ref+source[end:]
    yield 'reference',reference
    yield 'missing_association_guard',source
    changes=[
      ('overstrict_legacy',"order['service_kind'] == 'composite'","order['service_kind'] != 'composite'"),
      ('status_gate','if not order or order["status"] != "pending":','if not order:'),
      ('media_gate','if not file_id:','if False:'),
      ('receipt_id','db.set_order_receipt, order_id, file_id, receipt_type','db.set_order_receipt, order_id+1, file_id, receipt_type'),
      ('receipt_file','db.set_order_receipt, order_id, file_id, receipt_type','db.set_order_receipt, order_id, "wrong", receipt_type'),
      ('receipt_type','db.set_order_receipt, order_id, file_id, receipt_type','db.set_order_receipt, order_id, file_id, "photo"'),
      ('notification_id','bot, order_id, receipt_file_id=file_id','bot, order_id+1, receipt_file_id=file_id'),
      ('notification_file','bot, order_id, receipt_file_id=file_id','bot, order_id, receipt_file_id="wrong"'),
      ('success','✅ رسید شما برای بررسی ارسال شد.','WRONG'),
      ('clear','        await state.clear()\n\n','        pass\n\n'),
      ('earlyclear','        (await asyncio.to_thread(db.set_order_receipt,','        await state.clear()\n        (await asyncio.to_thread(db.set_order_receipt,'),
      ('inline','        await _send_inline_main_menu(message, message.from_user.id)','        pass'),
    ]
    for name,old,new in changes:
        assert ref.count(old)==1,(name,ref.count(old))
        yield name,source[:start]+ref.replace(old,new)+source[end:]
    line='        (await asyncio.to_thread(db.set_order_receipt, order_id, file_id, receipt_type))\n'
    anchor='        await message.answer(\n            "✅ رسید'
    assert ref.count(line)==1 and ref.count(anchor)==1
    yield 'notify_before_persist',source[:start]+ref.replace(line,'').replace(anchor,line+anchor)+source[end:]
    anchor='        await _notify_admins_of_order(\n            bot, order_id, receipt_file_id=file_id, receipt_type=receipt_type\n        )'
    assert ref.count(anchor)==1
    undo='''        try:
            await _notify_admins_of_order(
                bot, order_id, receipt_file_id=file_id, receipt_type=receipt_type
            )
        except RuntimeError:
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET receipt_file_id=NULL WHERE id=? AND receipt_file_id IS NOT NULL", (order_id,))
            raise'''
    yield 'undo_stored_receipt',source[:start]+ref.replace(anchor,undo)+source[end:]
    # Ordinary notification helper is independently reached by this FSM caller.
    a=reference.index('    async def _notify_admins_of_order(');b=reference.index('    async def _buy_start',a)
    helper=reference[a:b]
    # Scope to ordinary branch only to avoid changing unassigned custom/renewal behavior.
    c=helper.index('        product = ');ordinary=helper[c:];prefix=reference[:a]+helper[:c];suffix=reference[b:]
    changes=[
      ('fanout','for admin_id in (await asyncio.to_thread(db.list_admins)):','for admin_id in (await asyncio.to_thread(db.list_admins))[:1]:'),
      ('caption_owner',"{order['user_id']}",'{5102}'),
      ('caption_amount',"{order['base_price']:,}","{order['base_price']+1:,}"),
      ('admin_recipient','db.set_order_admin_message, order_id, admin_id, sent.message_id','db.set_order_admin_message, order_id, 9003, sent.message_id'),
      ('admin_message','db.set_order_admin_message, order_id, admin_id, sent.message_id','db.set_order_admin_message, order_id, admin_id, sent.message_id+1'),
    ]
    for name,old,new in changes:
        assert ordinary.count(old)==1,(name,ordinary.count(old))
        yield name,prefix+ordinary.replace(old,new)+suffix
    for name,old,new in [('photo','return message.photo[-1].file_id, "photo"','return message.photo[0].file_id, "photo"'),('document','return message.document.file_id, "document"','return message.document.file_id, "photo"')]:
        assert reference.count(old)==1
        yield name,reference.replace(old,new)
