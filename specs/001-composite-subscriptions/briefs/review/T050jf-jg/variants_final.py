"""Add explicit repeat/partial-persistence mutations to original exact variants."""
from variants import SOURCES,variants as original

def variants(source):
    yield from original(source)
    start=source.index('    async def receive_topup_receipt(');end=source.index('    @router.message(WalletTopup.waiting_receipt)',start);body=source[start:end]
    line='        (await asyncio.to_thread(db.set_topup_receipt, topup_id, file_id, receipt_type))'
    # Catch only after insert succeeded: remove that already committed row on receipt error.
    replacement='''        try:
    '''+line+'''
        except RuntimeError:
            with db._get_conn() as conn:
                conn.execute("DELETE FROM wallet_topups WHERE id=?", (topup_id,))
            raise'''
    assert body.count(line)==1
    yield 'rollback_insert_on_receipt_fault',source[:start]+body.replace(line,replacement)+source[end:]
    line='        topup_id = (await asyncio.to_thread(db.create_topup, message.from_user.id, amount))'
    assert body.count(line)==1
    yield 'duplicate_create',source[:start]+body.replace(line,line+'\n'+line)+source[end:]
    # An unhandled notification DB fault must not undo an already stored receipt.
    line='        user_row = (await asyncio.to_thread(db.get_user, message.from_user.id))'
    replacement='''        try:
    '''+line+'''
        except RuntimeError:
            with db._get_conn() as conn:
                conn.execute("UPDATE wallet_topups SET receipt_file_id=NULL WHERE id=?", (topup_id,))
            raise'''
    assert body.count(line)==1
    yield 'undo_receipt_on_user_fault',source[:start]+body.replace(line,replacement)+source[end:]
