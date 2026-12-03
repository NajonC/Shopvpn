"""R43/R44 SQL reference and independently bound query mutations; scratch only."""
import ast,json
SOURCES=['database.py'];EXPECT={}
X="NOT EXISTS (SELECT 1 FROM reseller_requests r JOIN products p ON p.id = r.supply_product_id WHERE extra_gateway_invoices.kind = 'reseller_request' AND r.id = extra_gateway_invoices.ref_id AND r.supply_model = 'fixed_product' AND p.service_kind = 'composite')"
ORDER="NOT EXISTS (SELECT 1 FROM orders o JOIN products p ON p.id = o.product_id WHERE extra_gateway_invoices.kind = 'reseller_request' AND o.id = extra_gateway_invoices.ref_id AND (o.service_kind = 'composite' OR p.service_kind = 'composite'))"
QUERIES={
 'list_gateway':('list_extra_invoices','SELECT * FROM extra_gateway_invoices WHERE gateway=? ORDER BY id DESC LIMIT ?','SELECT * FROM extra_gateway_invoices WHERE gateway=? AND '+X+' ORDER BY id DESC LIMIT ?'),
 'list_all':('list_extra_invoices','SELECT * FROM extra_gateway_invoices ORDER BY id DESC LIMIT ?','SELECT * FROM extra_gateway_invoices WHERE '+X+' ORDER BY id DESC LIMIT ?'),
 'open':('list_open_extra_invoices',"AND gateway != 'tgstars' ORDER BY id LIMIT ?","AND gateway != 'tgstars' AND "+X+' ORDER BY id LIMIT ?'),
 'expire':('expire_stale_extra_invoices',"WHERE gateway=? AND status IN ('new','pending') AND created_at < ?","WHERE gateway=? AND status IN ('new','pending') AND created_at < ? AND "+X),
 'purge':('purge_old_extra_invoices',"AND COALESCE(updated_at, created_at) < ?","AND COALESCE(updated_at, created_at) < ? AND "+X),
}
CANCEL_SQL='SELECT 1 FROM extra_gateway_invoices WHERE id=? AND NOT ('+X+')'
CANCEL='            blocked = conn.execute('+json.dumps(CANCEL_SQL)+', (id_,)).fetchone()\n            if blocked:\n                raise ValueError("Unsupported composite fixed-request cancellation")\n'
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
    node,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.FunctionDef) and n.name==name];lines=s.splitlines(keepends=True)
    result=''.join(lines[:node.lineno-1])+fn(''.join(lines[node.lineno-1:node.end_lineno]))+''.join(lines[node.end_lineno:]);ast.parse(result);return result

def variants(db):
    ref=db
    for entry,(name,old,new) in QUERIES.items():ref=change(ref,name,lambda s,old=old,new=new:once(s,json.dumps(old),json.dumps(new)))
    ref=change(ref,'cancel_and_delete_extra_invoice',lambda s:once(s,'            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))',CANCEL+'            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))'))
    yield 'reference',ref
    def emit(entry,label,fn,mode='protected',reason=None):
        name=QUERIES[entry][0] if entry!='cancel' else 'cancel_and_delete_extra_invoice';key=entry+'_'+label
        text=change(ref,name,fn);assert text!=ref
        EXPECT[key]=[(entry,mode,reason or ('selected fixed-request SQL exclusion' if entry.startswith('list') or entry=='open' else 'selected fixed-request bulk expiry' if entry=='expire' else 'selected fixed-request purge' if entry=='purge' else 'selected fixed-request cancellation before DELETE'))]
        return key,text
    for entry in ['list_gateway','list_all','open','expire','purge','cancel']:
        sql=QUERIES[entry][2] if entry!='cancel' else CANCEL_SQL
        for label,expr,mode in [
            ('omit','1','protected'),
            ('invoice_id',X.replace('r.id = extra_gateway_invoices.ref_id','r.id = extra_gateway_invoices.id'),'protected'),
            ('order_namespace',ORDER,'protected'),
            ('product_id',X.replace('p.id = r.supply_product_id','p.id = r.id'),'protected'),
            ('unrelated',X.replace('p.id = r.supply_product_id','1=1'),'unrelated_request'),
            ('kind',X.replace("extra_gateway_invoices.kind = 'reseller_request'",'1=1'),'wallet_collision'),
            ('strict',"extra_gateway_invoices.kind != 'reseller_request'",'legacy')]:
            yield emit(entry,label,lambda s,sql=sql,expr=expr:once(s,json.dumps(sql),json.dumps(sql.replace(X,expr))),mode)
        if entry.startswith('list'):
            inner=sql.replace(' AND '+X,'').replace(' WHERE '+X,'')
            late='SELECT * FROM ('+inner+') AS extra_gateway_invoices WHERE '+X
            yield emit(entry,'late_limit',lambda s,sql=sql,late=late:once(s,json.dumps(sql),json.dumps(late)))
        elif entry=='open':
            old=QUERIES[entry][1]
            def late_open(s):
                full='SELECT * FROM extra_gateway_invoices WHERE status IN (\'new\',\'pending\') '
                return once(s,json.dumps(full)+'\n                '+json.dumps(sql),json.dumps('SELECT * FROM ('+full+old+') AS extra_gateway_invoices WHERE '+X))
            yield emit(entry,'late_limit',late_open)
        elif entry=='cancel':
            def late_cancel(s):
                return once(once(s,CANCEL,''),'            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))','            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))\n'+CANCEL.rstrip())
            yield emit(entry,'late_delete',late_cancel)
            yield emit(entry,'reason',lambda s:once(s,'Unsupported composite fixed-request cancellation','Unavailable'),reason='explicit selected fixed-request cancellation refusal')
            yield emit(entry,'selected_delete_id',lambda s:once(s,'("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))','("DELETE FROM extra_gateway_invoices WHERE id=?", (id_+1,))'),'legacy')
        else:
            # The predicate is inspected only after the first unfiltered SQL write.
            def late_write(s,sql=sql,entry=entry):
                s=once(s,json.dumps(sql),json.dumps(sql.replace(' AND '+X,'')))
                indent='                ' if entry=='expire' else '            '
                return s.rstrip()+'\n'+indent+'conn.execute('+json.dumps('SELECT 1 FROM extra_gateway_invoices WHERE NOT ('+X+')')+').fetchall()\n'
            yield emit(entry,'late_write',late_write)
    for entry,a,b,mode,reason in [
        ('list_gateway','gateway=?','gateway!=?','legacy','selected fixed-request SQL exclusion'),
        ('list_all','ORDER BY id DESC','ORDER BY id ASC','legacy','selected fixed-request SQL exclusion'),
        ('open','ORDER BY id LIMIT','ORDER BY id DESC LIMIT','legacy','selected fixed-request SQL exclusion'),
        ('open',"gateway != 'tgstars'","gateway = 'tgstars'",'legacy','selected fixed-request SQL exclusion'),
        ('open',"status IN ('new','pending')","status IN ('new','pending','completed')",'legacy','exact allowed invoice selection and ordering'),
        ('expire','created_at < ?','created_at <= ?','legacy','selected fixed-request bulk expiry'),
        ('purge','COALESCE(updated_at, created_at) < ?','COALESCE(updated_at, created_at) <= ?','legacy','selected fixed-request purge'),
        ('purge','COALESCE(updated_at, created_at)','COALESCE(created_at, updated_at)','legacy','selected fixed-request purge')]:
        sql=QUERIES[entry][2]
        # open status lives in the adjacent literal, not its query suffix.
        if entry=='open' and a.startswith('status'):
            yield emit(entry,'eligibility_status',lambda s,a=a,b=b:once(s,a,b),mode,reason)
        else:yield emit(entry,'positive_'+str(len(EXPECT)),lambda s,sql=sql,a=a,b=b:once(s,json.dumps(sql),json.dumps(once(sql,a,b))),mode,reason)
    yield emit('expire','timestamp',lambda s:once(s,'(now.isoformat(), key, cutoff)','("wrong-timestamp", key, cutoff)'),'legacy','selected fixed-request bulk expiry')
