"""Finite packet metadata, raw evidence and process settlement; no behavior run."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');BASE=Path('/home/nojan/.local/state/shopvpn-batch97-20261204')
HERE=Path(sys.argv[1]).resolve();PACKET=HERE.name[-3:]
read=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 entry=read(BASE/'entry.json');campaign=read(HERE/'campaign-review.json');full=read(HERE/'full-run-review.json');runs=[];services={}
 for kind,review in [('campaign',campaign),('full',full)]:
  run=Path(review['run_dir']);record={n:read(run/(n+'.json')) for n in ('manifest','result','reviewed','notification')}
  assert record['manifest']['thread_id']==entry['own_thread'] and record['result']['source_changed'] is False and record['notification']['status']=='delivered'
  record.update(run_id=run.name,launch_record=str(BASE/(PACKET+'-'+kind+'-launch'+('-limits' if PACKET=='P43' and kind=='campaign' else ''))/'launch-record.json'));runs.append(record)
  unit='shopvpn-batch97-'+PACKET.lower()+'-'+kind+('-limits' if PACKET=='P43' and kind=='campaign' else '')+'.service'
  state=subprocess.check_output(['systemctl','--user','show',unit,'-p','MainPID','-p','ActiveState','-p','SubState'],text=True)
  assert 'MainPID=0' in state and 'ActiveState=inactive' in state;services[unit]=state
 for name in ('evidence.json','full-inputs.json'):
  assert not Path(read(HERE/name)['scratch']).exists()
 assert all(sha(ROOT/p)==v for p,v in entry['exclusions'].items())
 changed=[p for p,v in entry['tracked_hashes'].items() if sha(ROOT/p)!=v]
 assert changed in ([],['specs/001-composite-subscriptions/tasks.md']),changed
 if changed:
  old=subprocess.check_output(['git','show',entry['head']+':'+changed[0]],text=True);assert (ROOT/changed[0]).read_text().startswith(old)
 spec=importlib.util.spec_from_file_location('runtime',HERE.parent/'T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);rt=m.observe();assert rt['identity']==read(BASE/'runtime-baseline.json')['identity'];(HERE/'runtime-preservation.json').write_text(json.dumps(rt,indent=2)+'\n')
 (HERE/'preservation.json').write_text(json.dumps({'entry_head':entry['head'],'all17exclusions':entry['exclusions'],'all17match':True,'changed_entry_paths':changed,'production_and_accepted_evidence_bytes_unchanged':True,'runtime_identity':rt['identity_sha256']},indent=2)+'\n')
 record={'status':'all_packet_checks_notifications_services_terminal_reviewed','runs':runs,'owned_services':services,'all_owned_scratch_cleaned':True,'pending_packet_checks':0,'whole_excluded_campaigns':[],'all_excluded_credit':0}
 (HERE/(PACKET+'-settlement.json')).write_text(json.dumps(record,indent=2)+'\n')
 paths=set()
 for root in [Path(read(HERE/'evidence.json')['logs']),Path(read(HERE/'full-inputs.json')['diagnostics']),*[Path(r['run_dir']) for r in (campaign,full)],*[BASE/(PACKET+'-'+kind+'-launch'+('-limits' if PACKET=='P43' and kind=='campaign' else '')) for kind in ('campaign','full')]]:
  paths.update(p for p in root.rglob('*') if p.is_file())
 paths.update(p for p in BASE.iterdir() if p.is_file())
 rows=[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(paths)]
 (HERE/(PACKET+'-external-evidence-index.json')).write_text(json.dumps({'files':rows,'files_count':len(rows),'bytes':sum(r['bytes'] for r in rows),'mismatches':[]},indent=2)+'\n')
 print(json.dumps({'packet':PACKET,'runs':len(runs),'external_files':len(rows),'runtime':rt['identity_sha256'],'pending':0}))
if __name__=='__main__':main()
