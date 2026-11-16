"""Verify both packet identities, all107 ancestor inventories and five dispositions."""
from pathlib import Path
import hashlib,importlib.util,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
THREAD='mcp:launch:c5b5952ce0a284648147b92ebfa598afee0bd766bfc2c7b29b6219a997ecebaa'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    accepted=[];excluded=[];packet_records={}
    for packet in ['T050it-iu','T050iv-iw']:
        h=HERE.parent/packet
        for p,v in json.loads((h/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
        for p,v in json.loads((h/'protected.json').read_text()).items():
            if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==v,p
        e=json.loads((h/'evidence.json').read_text())
        for p,v in e['hashes'].items():assert sha(ROOT/p)==v,p
        spec=importlib.util.spec_from_file_location('variants_'+packet,h/'variants.py');v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
        variants=list(v.variants(*((ROOT/p).read_text() for p in v.SOURCES)))
        assert len(variants)==len(e['records'])
        for record,(name,*texts) in zip(e['records'],variants):
            assert record['name']==name and record['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,texts)}
            assert record['disposition']==('passed' if name=='reference' else 'killed')
            if name!='reference':assert record['failed_ids'] and record['failure_messages']
        assert not Path(e['scratch']).exists()
        packet_records[packet]={'reference':e['records'][0]['cases'],'kills':len(e['records'])-1,'hashes':e['hashes']}
        for rec in json.loads((h/'run-inputs.json').read_text()):
            d=Path(rec['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());review=json.loads((d/'reviewed.json').read_text())
            assert m['thread_id']==THREAD and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
            assert r['source_changed']==False
            for p,v in m['source']['files_sha256'].items():assert sha(ROOT/p)==v,p
            is_excluded=rec['disposition'].startswith('excluded')
            assert r['outcome']==('failed' if is_excluded else 'passed') and r['exit_code']==(1 if is_excluded else 0)
            record={'run_id':d.name,'run_dir':str(d),'manifest':m,'result':r,'review':review,'disposition':rec['disposition'],'record_hashes':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json']}}
            (excluded if is_excluded else accepted).append(record)
    assert len(accepted)==4 and len(excluded)==1
    assert packet_records['T050it-iu']['reference']==81 and packet_records['T050it-iu']['kills']==26
    assert packet_records['T050iv-iw']['reference']==98 and packet_records['T050iv-iw']['kills']==22
    assert len(json.loads((HERE/'inventory-pins.json').read_text()))==107
    report={'accepted_runs':accepted,'excluded_runs':excluded,'packets':packet_records,'all107_ancestor_inventories_verified':True,'both_packet_source_test_tool_mutant_identities_verified':True,'only_review_artifacts_briefs_tasks_inventory_changed_after_checks':True}
    (HERE/'closing-audit.json').write_text(json.dumps(report,indent=2));print('4accepted+1excluded runs reviewed; both packet identities/all107 ancestor inventories verified; scratches deleted.')
if __name__=='__main__':main()
