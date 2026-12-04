"""Bounded batch97 preservation/accounting of immutable prior inputs; no behavior execution."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__import__('sys').argv[1]).resolve();BASE=Path('/home/nojan/.local/state/shopvpn-batch97-20261204');REV=HERE.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
 entry=read(BASE/'entry.json');package=Path('/home/nojan/shopvpn-handoffs/return87-review-mm7d2d6r/shopvpn-return-batch87-2026-12-01');manifest=read(package/'return-manifest.json');assert entry['exclusions']==manifest['preserved_untracked_sha256'] and len(entry['exclusions'])==17
 assert all(sha(ROOT/p)==v for p,v in entry['exclusions'].items())
 changed=[p for p,v in entry['tracked_hashes'].items() if sha(ROOT/p)!=v];assert changed==['specs/001-composite-subscriptions/tasks.md'],changed
 oldtask=subprocess.check_output(['git','show',entry['head']+':specs/001-composite-subscriptions/tasks.md'],cwd=ROOT,text=True);assert (ROOT/'specs/001-composite-subscriptions/tasks.md').read_text().startswith(oldtask)
 restored=read(package/'return-evidence-index.json');restored_root=Path('/home/nojan/shopvpn-handoffs/return87-review-mm7d2d6r/evidence-batch87-8_qkjj61');bad=[]
 for row in restored['files']:
  path=restored_root/row['archive_path']
  if not path.is_file() or path.stat().st_size!=row['bytes'] or sha(path)!=row['sha256']:bad.append(str(path))
 assert not bad,bad;assert len(restored['files'])==12002 and sum(r['bytes'] for r in restored['files'])==1241807891
 prior={}
 for label,path in [('88','T050-R-P26/B13-external-evidence-index.json'),('89','T050-R-P28/B14-external-evidence-index.json'),('90','T050-R-P30/B15-external-evidence-index.json'),('91','T050-R-P32/B16-current-external-evidence-index.json'),('92','T050-R-P34/B17-current-external-evidence-index.json'),('93','T050-R-P36/B18-current-external-evidence-index.json'),('94P37','T050-R-P37/P37-external-evidence-index.json'),('94P38','T050-R-P38/P38-external-evidence-index.json'),('94final','T050-R-P38/B19-current-external-evidence-index.json'),('95P39','T050-R-P39/P39-external-evidence-index.json'),('95P40','T050-R-P40/P40-external-evidence-index.json'),('95final','T050-R-P40/B20-current-external-evidence-index.json'),('96P41','T050-R-P41/P41-external-evidence-index.json'),('96P42','T050-R-P42/P42-external-evidence-index.json'),('96final','T050-R-P42/B21-current-external-evidence-index.json'),('97P43','T050-R-P43/P43-external-evidence-index.json'),('97P44','T050-R-P44/P44-external-evidence-index.json')]:
  p=REV/path;data=read(p);bad=[]
  for row in data['files']:
   f=Path(row['path'])
   if not f.is_file() or f.stat().st_size!=row['bytes'] or sha(f)!=row['sha256']:bad.append(str(f))
  assert not bad,(label,bad);prior[label]={'index':str(p.relative_to(ROOT)),'index_sha256':sha(p),'files':len(data['files']),'bytes':sum(r['bytes'] for r in data['files']),'mismatches':bad}
 spec=importlib.util.spec_from_file_location('identity',REV/'T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);runtime=m.observe();assert runtime['identity']==read(BASE/'runtime-baseline.json')['identity'];(HERE/'B22-runtime-final.json').write_text(json.dumps(runtime,indent=2)+'\n')
 result={'entry_head':entry['head'],'all_preexisting_tracked_bytes_unchanged_except_authorized_additive_taskpointers':True,'changed_entry_paths':changed,'all17exclusions':entry['exclusions'],'all17match_returnmanifest_and_entry':True,'return_manifest_sha256':sha(package/'return-manifest.json'),'return_evidence_index_sha256':sha(package/'return-evidence-index.json'),'restored_files':len(restored['files']),'restored_bytes':sum(r['bytes'] for r in restored['files']),'restored_mismatches':bad,'prior_external_indexes':prior,'runtime_identity_stable_entry_checks_review_acceptance_final':runtime['identity_sha256'],'interpreter_sha256':runtime['identity']['interpreter_sha256'],'stdlib_files':runtime['identity']['stdlib_file_count'],'stdlib_sha256':runtime['identity']['stdlib_content_sha256'],'dependency_freeze_sha256':runtime['identity']['dependency_freeze_sha256'],'no_environment_configuration_changes':True,'historical_dispositions':['original36/GAP01/C01–C21/R01–R67 preserved within acceptedbounds','12002restoredfiles readonly rehashed,neverreimported','historicalreports are static evidence,notclaimedlive sisterthreadreads','overwrittenstandalonesummary reconstructed; originalhashnotcaptured; neverclaimoriginalbytesretained','SQLite retainedDB/WAL/SHMdescriptorconcern unresolved/unwaived','oldRepositoryBusy/timeouts/SIGTERMexactsender/roottrigger UNKNOWN','approvedbarrierhelpers andcompactparsercharacterizations unchanged','manualpayment/fullrenewal/topup/inviteonly/nonfixedfreeform exceptions preserved','T192/T211–T214/web/live/payment/G-P/releasegates separateunwaived'],'hooks':'No .specify/extensions.yml;none registered.'}
 (HERE/'B22-preservation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'restored_files':result['restored_files'],'restored_bytes':result['restored_bytes'],'all17match':True,'prior_indexes':list(prior),'runtime':runtime['identity_sha256']}))
if __name__=='__main__':main()
