"""Independently reconstruct generated sources and match intended caller assertions."""
from pathlib import Path
import hashlib,json,sys
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def review(run):
 run=Path(run);manifest=json.loads((run/'manifest.json').read_text());result=json.loads((run/'result.json').read_text());log=(run/'check.log').read_text();e=json.loads((HERE/'evidence.json').read_text())
 assert result['outcome']=='passed' and result['exit_code']==0 and result['source_changed'] is False
 assert manifest['thread_id']=='mcp:launch:beddc6c178727c7277a5fb93420dff08d7fa808e6797cc5f2420137f768fba8e'
 for p,h in e['inputs'].items():assert sha(ROOT/p)==h,p
 for p,h in manifest['source']['files_sha256'].items():assert sha(ROOT/p)==h,p
 assert sha(Path(e['interpreter']).resolve())==e['interpreter_sha256']
 baseline=[(ROOT/p).read_text() for p in SOURCES]
 generated={name:{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)} for name,*texts in [('production',*baseline)]+list(variants(*baseline))}
 records=e['records'];assert set(generated)=={r['name'] for r in records}
 for r in records:
  assert generated[r['name']]==r['generated_source_sha256'],r['name']
  assert not any('HTTP500' in m or not m.startswith(('AssertionError:','assert ')) for m in r['failure_messages'])
  if r['name']=='reference':assert r['failed_ids']==[] and r['disposition']=='passed'
  elif r['name']=='production':assert len(r['failed_ids'])==4 and all(any(m in i for m in ['[order]','[product]']) for i in r['failed_ids'])
  else:
   assert r['failed_ids'] and r['disposition']=='killed'
   entry=r['name'].split('_')[0]
   assert all(('test_admin_noapay_entry' if entry=='noapay' else 'test_signed_nowpayments_ipn') in i for i in r['failed_ids']),r['name']
   if r['name'].endswith(('_omit','_late')):assert all(any(m in i for m in ['[order]','[product]']) for i in r['failed_ids'])
   if entry in {'catalog','quote','overview'}:
    assert all(entry in i or ('nonfixed' in i and entry=='overview') for i in r['failed_ids']),r['name']
   if r['name'] in {f'{f}_{m}' for f in ['catalog','quote','overview'] for m in ['omit','late']}:
    assert all('[composite-' in i for i in r['failed_ids'])
 assert e['scratch_cleaned'] and not Path(e['scratch']).exists()
 output={'manifest':manifest,'result':result,'log_sha256':sha(run/'check.log'),'independent_generated_identity_review':True,'all_intended_assertion_ids_and_reasons_reviewed':True,'reference_passes':records[1]['cases'],'valid_kills':len(records)-2,'production_failures':records[0]['failed_ids'],'records':[{k:r[k] for k in ['name','disposition','failed_ids','failure_messages']} for r in records]}
 (HERE/'campaign-review.json').write_text(json.dumps(output,indent=2)+'\n');print('reviewed',output['reference_passes'],output['valid_kills'])
if __name__=='__main__':review(sys.argv[1])
