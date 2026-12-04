"""Finite packet run receipts, owned-service settlement and immutable external index."""
from pathlib import Path
import hashlib,json,subprocess,sys
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(sys.argv[1]).resolve();PACKET=HERE.name[-3:];BASE=Path('/home/nojan/.local/state/shopvpn-batch95-20261204')
read=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 records=[];paths=set();services={}
 for folder in sorted(BASE.glob(PACKET+'-*-launch*')):
  p=folder/'launch-record.json'
  if not p.exists():continue
  launch=read(p);run=Path(launch['run_dir']);record={'run_id':launch['run_id'],'launch_record':str(p)}
  for n in ['manifest','result','notification','reviewed']:
   f=run/(n+'.json');assert f.exists(),f;record[n]=read(f)
  assert record['manifest']['thread_id']=='mcp:launch:2bbefb0bac2813a1775760a3fbff1bbb6e0d85422f15cce42f389ab6383b62f0';assert record['notification']['status']=='delivered';records.append(record)
  paths.update(f for f in run.rglob('*') if f.is_file());paths.update(f for f in folder.rglob('*') if f.is_file())
  unit=folder.name.replace(PACKET+'-','shopvpn-batch95-'+PACKET.lower()+'-').replace('-launch','')+'.service';state=subprocess.check_output(['systemctl','--user','show',unit,'--property=ActiveState,SubState,MainPID'],text=True);assert 'MainPID=0' in state and 'ActiveState=inactive' in state,(unit,state);services[unit]=state
 for evidence in [HERE/'evidence.json',*HERE.glob('excluded-campaign-*/evidence.json')]:
  e=read(evidence);paths.update(f for f in Path(e['logs']).rglob('*') if f.is_file());assert not Path(e['scratch']).exists()
 inputs=read(HERE/'full-inputs.json');paths.update(f for f in Path(inputs['diagnostics']).rglob('*') if f.is_file());assert not Path(inputs['scratch']).exists()
 paths.update(p for p in [BASE/'entry.json',BASE/'runtime-baseline.json',BASE/'t3-quiet',BASE/'cli-preflight.json',BASE/'launch-preflight-failure.txt'] if p.is_file())
 index={'files':[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(paths)],'purpose':'Current packet raw evidence including whole excludedcampaigns; index membership confers no acceptance credit.'};(HERE/(PACKET+'-external-evidence-index.json')).write_text(json.dumps(index,indent=2)+'\n')
 report={'status':'all_packet_checks_notifications_services_terminal_reviewed','runs':records,'owned_services':services,'all_owned_scratch_cleaned':True,'pending_packet_checks':0,'all_excluded_credit':0};(HERE/(PACKET+'-settlement.json')).write_text(json.dumps(report,indent=2)+'\n');print(PACKET,len(records),'terminal runs',len(index['files']),'external files')
if __name__=='__main__':main()
