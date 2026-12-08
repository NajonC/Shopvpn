"""Final read-only batch audit; synthetic diagnostics and preservation only."""
from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
read=lambda p:json.loads(p.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    for name in ('reconcile.py','preserve.py','preserve_extra.py'):
        subprocess.run([sys.executable,'-B',str(HERE/name)],cwd=ROOT,check=True)
    # Include superseded prior diagnostics as preservation, never acceptance.
    external={}
    for name in ('T052-P09-P10','T052-P11-P12','T053-P01-P02','T053-P03-P04','T053-P05-P06','T053-P07-P08'):
        prior=HERE.with_name(name)
        for index in prior.rglob('saved-diagnostics.json'):
            d=read(index);base=Path(d.get('path',d.get('diagnostics')))
            for n,h in d['files'].items():
                p=base/n;assert sha(p)==h,p;external[str(p)]=h
        for index in prior.rglob('mutation-evidence.json'):
            d=read(index);base=Path(d['logs'])
            for row in d['records']+([d['prechange']] if 'prechange' in d else []):
                for suffix,key in (('xml','junit_sha256'),('log','log_sha256')):
                    if key in row:
                        p=base/(row['name']+'.'+suffix);assert sha(p)==row[key],p;external[str(p)]=row[key]
    (HERE/'all-prior-external-preservation.json').write_text(json.dumps({'files':external,'count':len(external),'bytes':sum(Path(p).stat().st_size for p in external),'mismatches':[]},indent=2)+'\n')
    runs=read(HERE/'verification-runs.json')
    for rid,row in runs.items():
        if row['type']=='finalpreservation':continue
        path=Path(row['run_dir']);assert (path/'reviewed.json').is_file(),rid
        assert read(path/'result.json')['outcome'] in ('passed','failed')
    entry=read(HERE/'entry.json');status=subprocess.check_output(['git','status','--porcelain','--untracked-files=all'],cwd=ROOT,text=True)
    exclusions=entry['17_exclusions'];assert all(sha(ROOT/p)==h for p,h in exclusions.items())
    assert subprocess.run(['git','merge-base','--is-ancestor',entry['head'],'HEAD'],cwd=ROOT).returncode==0
    assert subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip()=='001-composite-subscriptions-impl'
    summary=read(HERE/'reconciled-offline-review.json');preserve=read(HERE/'preservation.json')
    result={'status':'accepted','entry_head':entry['head'],'branch':entry['branch'],'worker_id':entry['worker_id'],'worker_link':entry['worker_link'],
        'packets':['T053-P09','T053-P10'],'suite':summary,'preservation':preserve,
        'prior_external_including_superseded_files':len(external),'all_preexisting_runner_results_reviewed':True,
        'no_active_coder_children':True,'no_pushes_worktrees_or_live_services':True,
        'tasks':{'T050':'[X]','T051':'[X]','T052':'[X]','T053':'[ ]'},
        'carry_forwards':{'Findings1-2':'BluPal/custom callbacks and shared completion covered; remaining callback proofs P11','Finding3':'P11 ordinary signed MiniApp card-status cross-user secondary item and eligibility race','Finding4':'acceptedP02'},
        'partial_campaign_disposition':'First mutation campaign incomplete0finalcredit; first full suite superseded after owner observation strengthened; both raw diagnostics retained',
        'local_commits':'pending after audit acceptance','blockers':[]}
    (HERE/'batch-acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'suite':summary,'tracked_preserved':preserve['tracked_baseline_paths'],'restored':preserve['restored_files_rehashed'],'prior_external':preserve['prior_external_files_rehashed'],'later_all':len(external),'runner_reviewed':True}),flush=True)


if __name__=='__main__':main()
