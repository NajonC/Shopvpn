"""Check the separately diagnosed excluded T016 characterization run."""
from pathlib import Path
import json,hashlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def main():
 e=json.loads((HERE/'excluded-offline-review.json').read_text())
 assert e['disposition']=='ENTIRE RUN EXCLUDED; no counts reused'
 assert e['total']==19781 and e['expected_failure_count']==4563 and e['source_changed'] is False and e['scratch_deleted']
 identity='tests.characterization.test_order_approval::test_concurrent_approvals_settle_once'
 assert list(e['extra_failure'])==[identity] and 'AssertionError: assert 1 == 2' in e['extra_failure'][identity] and 'claim_order' in e['extra_failure'][identity]
 assert '1 passed' in e['diagnostic']['log'] and '0.15s' in e['diagnostic']['log']
 row=next(r for r in json.loads((HERE/'run-inputs.json').read_text()) if r['manifest']['run_id']=='7d234bf3e7484ee09c3fcfcbd3867d63')
 assert row['result']['exit_code']==1 and row['manifest']['source']==row['result']['source_after'] and not row['result']['source_changed']
 protected=json.loads((HERE/'protected.json').read_text())
 for p in ['tests/characterization/test_order_approval.py','handlers_admin.py']:
  assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==protected[p]
 assert (Path(row['run_dir'])/'reviewed.json').exists()
 assert not Path(json.loads((HERE/'excluded-offline-output.json').read_text())['scratch']).exists()
 print('excluded audit PASS: exact separate T016 failure, unchanged identities, diagnostic, no reused counts, cleanup')
if __name__=='__main__':main()
