"""Finite aggregate from exactly committed B17/B18/B19 accounting records; no behavior/audit."""
from pathlib import Path
from collections import Counter
import hashlib,json,subprocess
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text())
def main():
 inputs={};records={}
 for label,relative in [('B17','T050-R-P34/B17-accounting.json'),('B18','T050-R-P36/B18-accounting.json'),('B19','T050-R-P38/B19-accounting.json')]:
  path='specs/001-composite-subscriptions/briefs/review/'+relative;raw=subprocess.check_output(['git','show','HEAD:'+path],cwd=ROOT);assert raw==(ROOT/path).read_bytes();records[label]=json.loads(raw);inputs[label]={'path':path,'sha256':hashlib.sha256(raw).hexdigest(),'blob':subprocess.check_output(['git','rev-parse','HEAD:'+path],cwd=ROOT,text=True).strip(),'available_in_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
 packets={};b17,b18,b19=(records[k] for k in ('B17','B18','B19'))
 for p,full in zip(b17['packet_results'],b17['offline_results']):
  packet=p['packet'];packets[packet]={'batch':92,'commit':b17['packet_commits'][packet],'new_ids':p['production_ids'],'pass_ids':p['production_pass_ids'],'missing_by_task':{'T053':p['missing_T053']},'reference_all_ids':p['reference_all_ids'],'reference_dependency_ids':p['reference_dependency_ids'],'valid_mutation_kills':len(p['valid_required_mutation_ids']),'full':full}
 for packet,p in b18['packets'].items():
  packets[packet]={'batch':93,'commit':p['commit'],'new_ids':p['new_ids'],'pass_ids':p['new_pass_ids'],'missing_by_task':{p['implementing_task']:p['new_missing_ids_reasons']},'reference_all_ids':p['new_ids']+p['dependency_ids'],'reference_dependency_ids':p['dependency_ids'],'valid_mutation_kills':p['required_mutant_kills'],'full':p['complete_collection']}
 for packet,p in b19['packets'].items():
  packets[packet]={'batch':94,'commit':p['commit'],'new_ids':p['new_ids'],'pass_ids':p['new_pass_ids'],'missing_by_task':{p['implementing_task']:p['new_missing_ids_reasons']},'reference_all_ids':p['reference_all_ids'],'reference_dependency_ids':p['reference_dependency_ids'],'valid_mutation_kills':p['required_valid_mutation_kills'],'full':p['complete_offline']}
 assert list(packets)==['P33','P34','P35','P36','P37','P38'];new=[];passes=[];missing={};ref=[];deps=[]
 for packet,p in packets.items():
  fail={i:r for d in p['missing_by_task'].values() for i,r in d.items()};assert set(p['new_ids'])==set(p['pass_ids'])|set(fail) and not set(p['pass_ids'])&set(fail);assert not set(new)&set(p['new_ids']);assert set(p['new_ids'])<=set(p['reference_all_ids']) and len(p['reference_all_ids'])==len(p['new_ids'])+len(p['reference_dependency_ids'])
  new+=p['new_ids'];passes+=p['pass_ids'];ref+=p['reference_all_ids'];deps+=p['reference_dependency_ids']
  for task,d in p['missing_by_task'].items():
   for i,r in d.items():missing[i]={'task':task,'exact_reason':r,'canonical_reason':r.splitlines()[0],'packet':packet}
  p.update(new_unique_cases=len(p['new_ids']),new_production_passes=len(p['pass_ids']),new_failure_counts_by_task={t:len(d) for t,d in p['missing_by_task'].items()},accepted_reference_executions=len(p['reference_all_ids']),accepted_new_reference_executions=len(p['new_ids']),dependency_executions=len(p['reference_dependency_ids']),dependency_new_primary_credit=0,accepted_complete_offline_suites=1)
 assert len(new)==len(set(new))==228 and len(passes)==145 and len(missing)==83 and len(ref)==1143 and len(deps)==915
 bytask=Counter(v['task'] for v in missing.values());assert dict(bytask)=={'T053':66,'T052':17}
 exclusions={'92':b17['excluded_whole_campaigns_zero_credit'],'93':b18['whole_excluded_campaigns'],'94':b19['whole_excluded_campaigns']};excluded_count=sum(len(x) for x in exclusions.values());assert excluded_count==10
 b18_excluded_refs=sum(e.get('observed_reference_cases',e.get('observed_reference_executions',0)) for e in b18['whole_excluded_campaigns']);assert b18_excluded_refs==1323
 actual_reference_executions=b17['actual_execution_accounting']['actual_reference_case_executions_including_wholeexcluded']
 actual_reference_executions+=b18['accepted_reference_executions']+b18_excluded_refs+b19['actual_execution_accounting']['actual_reference_executions_including_excluded'];assert actual_reference_executions==2874
 frequency=Counter(ref);reference_unique=len(frequency);batches={}
 for batch in (92,93,94):
  group=[p for p in packets.values() if p['batch']==batch];batches[str(batch)]={'packets':[k for k,p in packets.items() if p['batch']==batch],'unique_new_cases':sum(p['new_unique_cases'] for p in group),'production_passes':sum(p['new_production_passes'] for p in group),'missing_by_task':dict(sum((Counter(p['new_failure_counts_by_task']) for p in group),Counter())),'accepted_reference_executions':sum(p['accepted_reference_executions'] for p in group),'dependency_executions':sum(p['dependency_executions'] for p in group),'valid_mutation_kills':sum(p['valid_mutation_kills'] for p in group),'accepted_complete_offline_suites':2}
 families=sorted(set(b17['closed_families'])|set(b18['closed_families'])|set(b19['closed_families']),key=lambda x:int(x[1:]));assert families==['R'+str(i) for i in range(53,62)]
 record={'scope':'Finite overall92–94 aggregate ONLY from committed B17/B18/B19 accounting. No broad closure audit/newbehavior/execution.','inputs':inputs,'batch_results':batches,'packets':packets,'packet_count':6,'family_union':families,'family_count':9,'unique_new_case_union':sorted(new),'unique_new_case_count':228,'new_pass_union':sorted(passes),'new_pass_count':145,'exact_missing_by_id':missing,'missing_counts_by_task':dict(bytask),'missing_count':83,'accepted_reference_executions':1143,'accepted_new_reference_executions':228,'accepted_dependency_executions':915,'dependency_new_primary_credit':0,'accepted_reference_unique_case_ids':sorted(frequency),'accepted_reference_unique_case_count':reference_unique,'accepted_reference_repeated_execution_count':1143-reference_unique,'accepted_reference_repeated_ids_counts':{i:c for i,c in frequency.items() if c>1},'actual_reference_executions_including_whole_excluded':actual_reference_executions,'excluded_reference_executions_zero_credit':actual_reference_executions-1143,'whole_excluded_campaign_count':excluded_count,'whole_excluded_campaigns':exclusions,'all_excluded_credit':0,'valid_mutation_kills':sum(p['valid_mutation_kills'] for p in packets.values()),'accepted_complete_offline_suites':6,'fullsuite_reexecutions_for_this_aggregate':0,'material_runtime_reverification_repeats_in92_94':0,'static_diagnostic_accounting_primary_credit':0,'no_partial_or_dependency_doublecount':True,'all_packets_unsplit':True,'T050_T051_T053':'remain unchecked; no production implementation','STOP':'94;no95/laterworker/extra correctivebatch/finalclosureaudit'}
 assert record['valid_mutation_kills']==461
 (HERE/'B19-finite-92-94-aggregate.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({'cases':228,'passes':145,'missing':dict(bytask),'ref':1143,'dependencies':915,'ref_unique':reference_unique,'ref_repeats':1143-reference_unique,'actual_ref_all':2874,'excluded_ref_zero':1731,'validkills':461,'fulls':6,'excludedcampaigns':10}))
if __name__=='__main__':main()
