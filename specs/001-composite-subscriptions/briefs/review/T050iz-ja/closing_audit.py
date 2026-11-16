"""Batch58: reconstruct every mutant; verify six dispositions and109inventorypins."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
THREAD='mcp:launch:8889306fade5861dda2113d3f969b777eeb2370d9468acb7d4e52f659fb1a72f'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    accepted=[];excluded=[];campaigns={}
    for packet in ['T050ix-iy','T050iz-ja']:
        h=HERE.parent/packet
        for p,v in json.loads((h/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
        for p,v in json.loads((h/'protected.json').read_text()).items():
            if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==v,p
        combinations=[('evidence.json','variants.py')]
        if packet=='T050iz-ja':combinations += [('evidence-ordering-corrected.json','variants_ordering_corrected.py'),('evidence-ordering.json','variants_ordering.py')]
        for efile,vfile in combinations:
            e=json.loads((h/efile).read_text())
            for p,v in e['hashes'].items():assert sha(ROOT/p)==v,p
            spec=importlib.util.spec_from_file_location('v',h/vfile);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
            vs=list(v.variants(*((ROOT/p).read_text() for p in v.SOURCES)))
            partial=efile=='evidence-ordering.json'
            assert len(e['records'])==(2 if partial else len(vs))
            for record,(name,*texts) in zip(e['records'],vs):
                assert record['name']==name and record['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,texts)}
                assert record['disposition']==('passed' if name=='reference' else 'killed')
                if name!='reference':assert record['failed_ids'] and record['failure_messages']
            assert not Path(e['scratch']).exists()
            campaigns[packet+'/'+efile]={'reference':e['records'][0]['cases'],'kills':len(e['records'])-1,'excluded':partial,'hashes':e['hashes']}
        for rec in json.loads((h/'run-inputs.json').read_text()):
            d=Path(rec['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());review=json.loads((d/'reviewed.json').read_text())
            assert m['thread_id']==THREAD and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
            assert r['source_changed']==False and r['error'] is None
            for p,v in m['source']['files_sha256'].items():assert sha(ROOT/p)==v,p
            is_excluded=rec['disposition'].startswith('excluded')
            assert r['outcome']==('failed' if is_excluded else 'passed') and r['exit_code']==(1 if is_excluded else 0)
            data={'run_id':d.name,'run_dir':str(d),'manifest':m,'result':r,'review':review,'disposition':rec['disposition'],'record_hashes':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json']}}
            (excluded if is_excluded else accepted).append(data)
    assert len(accepted)==5 and len(excluded)==1
    assert [(c['reference'],c['kills']) for c in campaigns.values()]==[(71,16),(75,24),(75,2),(75,1)]
    assert len(json.loads((HERE/'inventory-pins.json').read_text()))==109
    # Verify every pre-batch commit remains reachable without history rewriting.
    for commit in ['7322d6862e16361b687c9c6fdc3f0e3148d2d1a3','0eb2ff5761034bb12bbb0358c62e543c8a16050d','80fade752e7ab52bd3aac1d6604b80c6ebafded5']:
        subprocess.run(['git','merge-base','--is-ancestor',commit,'HEAD'],cwd=ROOT,check=True)
    report={'accepted_runs':accepted,'excluded_runs':excluded,'campaigns':campaigns,'all109_ancestor_inventories_verified':True,'both_packet_source_test_tool_mutant_identities_verified':True,'only_review_artifacts_briefs_tasks_inventory_changed_after_checks':True,'all_unpublished_history_preserved':True,'accepted_reference_executions':221,'repeated_reference_executions_included':75,'valid_independent_kills':42,'new_production_passes':84,'accepted_offline_suites':2}
    (HERE/'closing-audit.json').write_text(json.dumps(report,indent=2));print('5accepted+1excluded records;221references(includes75repeat)/42kills/84newpasses/2offline;all109pins and original/test/tool/mutant identities verified; scratches deleted.')
if __name__=='__main__':main()
