"""Independent webhook topup and actual credit SQL mutations; no reference shim needed."""
import ast
SOURCES=['miniapp/server.py','database.py']
def once(s,b,a):
    assert s.count(b)==1,(b,s.count(b));return s.replace(b,a)
def change(s,name,fn):
    tree=ast.parse(s)
    nodes=[n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name]
    assert len(nodes)==1,name
    n=nodes[0];lines=s.splitlines(keepends=True);start=sum(map(len,lines[:n.lineno-1]));end=sum(map(len,lines[:n.end_lineno]))
    return s[:start]+fn(s[start:end])+s[end:]
def variants(web,db):
    yield 'reference',web,db
    entry='api_plisio_webhook'
    def top(s,fn):
        start=s.index('    if invoice["kind"] == "wallet_topup":');end=s.index('    elif invoice["kind"] == "order":',start)
        return s[:start]+fn(s[start:end])+s[end:]
    for name,b,a in [
        ('repeat_gate','if invoice["status"] == "completed":','if False:'),
        ('skip_log','    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,\n                          raw_body=json.dumps(body, ensure_ascii=False))','    pass'),
        ('skip_invoice','    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)','    pass'),
    ]:yield name,change(web,entry,lambda s:once(s,b,a)),db
    for name,b,a in [
        ('skip_approve','db.approve_topup(invoice["ref_id"])','pass'),
        ('wrong_reference','db.approve_topup(invoice["ref_id"])','db.approve_topup(invoice["ref_id"]+1)'),
        ('recipient','"chat_id": invoice["user_id"]','"chat_id": 5101'),
        ('amount_text',"{invoice['amount_toman']:,}","{999:,}"),
        ('token','{tenant.bot_token}','wrong-token'),
        ('propagate_delivery','except Exception:','except ValueError:'),
        ('overstrict','db.approve_topup(invoice["ref_id"])','raise HTTPException(403, "unrelated composite topup banned")'),
    ]:yield name,change(web,entry,lambda s:top(s,lambda t:once(t,b,a))),db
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
        s=once(s,line,'')
        return once(s,'        with self._get_conn() as conn:',line+'        with self._get_conn() as conn:')
    yield 'credit_before_status',web,change(db,'approve_topup',reorder_credit)
    def reorder_notice(s):
        line='        db.approve_topup(invoice["ref_id"])\n'
        s=once(s,line,'')
        return s+line
    yield 'notice_before_approval',change(web,entry,lambda s:top(s,reorder_notice)),db
