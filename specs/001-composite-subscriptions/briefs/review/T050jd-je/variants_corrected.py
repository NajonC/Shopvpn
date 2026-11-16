"""Retain original variants, correct compensation to touch only an existing receipt."""
from variants import SOURCES,variants as original_variants
def variants(source):
    for name,text in original_variants(source):
        if name=='undo_stored_receipt_on_failure':
            before='UPDATE orders SET receipt_file_id=NULL,receipt_type=NULL WHERE id=?'
            after=before+' AND receipt_file_id IS NOT NULL'
            assert text.count(before)==1
            text=text.replace(before,after)
        yield name,text
