"""Independent generic topup caller + real approval/credit SQL mutations. No reference shim."""
import ast
SOURCES=['miniapp/server.py','database.py']
def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def change(s,name,fn):
    nodes=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];assert len(nodes)==1,name
    n=nodes[0];lines=s.splitlines(keepends=True);start=sum(map(len,lines[:n.lineno-1]));end=sum(map(len,lines[:n.end_lineno]));return s[:start]+fn(s[start:end])+s[end:]
def top(s,fn):
    start=s.index('    if invoice["kind"] == "wallet_topup":');end=s.index('    order_id = invoice["ref_id"]',start)
    return s[:start]+fn(s[start:end])+s[end:]
def variants(web,db):
    yield 'reference',web,db
    entry='_complete_generic_gateway_payment'
    for name,b,a in [
        ('skip_approve','db.approve_topup(invoice["ref_id"])','pass'),
        ('wrong_reference','db.approve_topup(invoice["ref_id"])','db.approve_topup(invoice["ref_id"]+1)'),
        ('overstrict','db.approve_topup(invoice["ref_id"])','raise ValueError("unrelated composite topup banned")'),
        ('recipient','            invoice["user_id"],','            5101,'),
        ('amount_text',"{invoice['amount_toman']:,}","{999:,}"),
        ('skip_notice','        await _notify(','        return\n        await _notify('),
    ]:yield name,change(web,entry,lambda s:top(s,lambda t:once(t,b,a))),db
    for name,b,a in [('token','{tenant.bot_token}','wrong-token'),('propagate_delivery','except Exception:','except ValueError:')]:
        yield name,change(web,entry,lambda s:change(s,'_notify',lambda t:once(t,b,a))),db
    for name,b,a in [
        ('skip_credit','self.add_wallet_credit(topup["user_id"], topup["amount"])','pass'),
        ('wrong_owner','self.add_wallet_credit(topup["user_id"], topup["amount"])','self.add_wallet_credit(9999, topup["amount"])'),
        ('wrong_amount','self.add_wallet_credit(topup["user_id"], topup["amount"])','self.add_wallet_credit(topup["user_id"], 7)'),
        ('duplicate_credit','self.add_wallet_credit(topup["user_id"], topup["amount"])','self.add_wallet_credit(topup["user_id"], 2*topup["amount"])'),
        ('status_guard',"AND status='pending'",''),
        ('lost_claim','if cur.rowcount == 0:','if False:'),
        ('missing_reference','if not topup:','if True:'),
        ('skip_status',"SET status='approved', updated_at=?","SET status='pending', updated_at=?"),
    ]:yield name,web,change(db,'approve_topup',lambda s:once(s,b,a))
    def reorder_credit(s):
        line='        self.add_wallet_credit(topup["user_id"], topup["amount"])\n'
        return once(once(s,line,''),'        with self._get_conn() as conn:',line+'        with self._get_conn() as conn:')
    yield 'credit_before_status',web,change(db,'approve_topup',reorder_credit)
    def reorder_notice(s):
        line='        db.approve_topup(invoice["ref_id"])\n'
        return once(once(s,line,''),'        return\n',line+'        return\n')
    yield 'notice_before_approval',change(web,entry,lambda s:top(s,reorder_notice)),db

_base_variants=variants
def variants(web,db):
    yield from _base_variants(web,db)
    entry='_complete_custom_gateway_payment'
    for name,b,a in [
        ('custom_skip_update','db.update_custom_gateway_invoice_status(invoice["id"], "completed")','pass'),
        ('custom_wrong_invoice','db.update_custom_gateway_invoice_status(invoice["id"], "completed")','db.update_custom_gateway_invoice_status(invoice["id"]+1, "completed")'),
        ('custom_skip_generic','await _complete_generic_gateway_payment(db, tenant, invoice)','pass'),
        ('custom_repeat_guard','if invoice["status"] == "completed":','if False:'),
    ]:yield name,change(web,entry,lambda s:once(s,b,a)),db
    def reorder(s):
        line='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")\n'
        return once(s,line,'')+line
    yield 'custom_settle_before_update',change(web,entry,reorder),db
