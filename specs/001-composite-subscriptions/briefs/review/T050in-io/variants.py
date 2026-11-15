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
    for name,b,a in [
        ('skip_credit','self.add_wallet_credit(topup["user_id"], topup["amount"])','pass'),
        ('wrong_owner','self.add_wallet_credit(topup["user_id"], topup["amount"])','self.add_wallet_credit(9999, topup["amount"])'),
        ('wrong_amount','self.add_wallet_credit(topup["user_id"], topup["amount"])','self.add_wallet_credit(topup["user_id"], 7)'),
        ('duplicate_credit','self.add_wallet_credit(topup["user_id"], topup["amount"])','self.add_wallet_credit(topup["user_id"], 2*topup["amount"])'),
        ('status_guard',"AND status='pending'",''),
        ('lost_claim','if cur.rowcount == 0:','if False:'),
        ('overstrict','if not topup:','if True:'),
        ('missing_guard','if not topup:','if False:'),
        ('skip_status',"SET status='approved', updated_at=?","SET status='pending', updated_at=?"),
        ('wrong_reference','topup = self.get_topup(topup_id)','topup = self.get_topup(topup_id+1)'),
        ('wrong_update_reference','isoformat(), topup_id)','isoformat(), topup_id+1)'),
        ('false_on_success','        return True','        return False'),
        ('true_on_no_claim','if cur.rowcount == 0:\n                return False','if cur.rowcount == 0:\n                return True'),
    ]:yield name,web,change(db,'approve_topup',lambda s:once(s,b,a))
    def reorder(s):
        line='        self.add_wallet_credit(topup["user_id"], topup["amount"])\n'
        return once(once(s,line,''),'        with self._get_conn() as conn:',line+'        with self._get_conn() as conn:')
    yield 'credit_before_status',web,change(db,'approve_topup',reorder)
