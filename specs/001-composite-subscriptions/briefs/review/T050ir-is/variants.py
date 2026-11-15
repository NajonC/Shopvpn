"""Direct reject SQL and no-money-side-effect mutations, exact function scope."""
from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parent.parent/'T050in-io/variants.py'
spec=importlib.util.spec_from_file_location('prior_variants',p);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
once=prior.once;change=prior.change
SOURCES=['database.py']
def variants(db):
    yield 'reference',db
    for name,b,a in [
      ('status_guard',"AND status='pending'",''),
      ('lost_claim','return cur.rowcount > 0','return True'),
      ('false_success','return cur.rowcount > 0','return False'),
      ('overstrict',"AND status='pending'","AND status='never'"),
      ('wrong_status',"SET status='rejected'","SET status='approved'"),
      ('wrong_reference','isoformat(), topup_id)','isoformat(), topup_id+1)'),
      ('wrong_timestamp','datetime.utcnow().isoformat()','"old-updated"'),
      ('erase_receipt',"SET status='rejected', updated_at=?","SET status='rejected', receipt_file_id=NULL, updated_at=?"),
      ('wrong_amount',"SET status='rejected', updated_at=?","SET status='rejected', amount=7, updated_at=?"),
      ('wrong_owner',"SET status='rejected', updated_at=?","SET status='rejected', user_id=5102, updated_at=?"),
      ('wallet_credit','        with self._get_conn() as conn:','        self.add_wallet_credit(5101, 1234)\n        with self._get_conn() as conn:'),
    ]:yield name,change(db,'reject_topup',lambda s:once(s,b,a))
