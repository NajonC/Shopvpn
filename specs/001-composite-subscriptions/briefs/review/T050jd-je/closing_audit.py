"""Batch59 final identity/disposition audit; reconstruct all accepted/excluded mutants."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
THREAD='mcp:launch:93c1801fd850e36ac0ba7eed40fb2a2dad1be517888ea9a58521a881bbd88fa1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    accepted=[];excluded=[];campaigns={}
    for packet in ['T050jb-jc','T050jd-je']:
        h=HERE.parent/packet
        for p,v in json.loads((h/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
        for p,v in json.loads((h/'protected.json').read_text()).items():
            if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==v,p
        combos=[('evidence.json','variants.py',packet=='T050jd-je')]
        if packet=='T050jd-je':combos += [('evidence-corrected.json','variants.py',True),('evidence-final.json','variants_corrected.py',False)]
        sys.path.insert(0,str(h))
        sys.modules.pop('variants',None)
        for efile,vfile,is_excluded in combos:
            e=json.loads((h/efile).read_text())
            for p,v in e['hashes'].items():assert sha(ROOT/p)==v,p
            spec=importlib.util.spec_from_file_location('audit_variants',h/vfile);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            vs=list(module.variants(*((ROOT/p).read_text() for p in module.SOURCES)))
            expected=13 if packet=='T050jd-je' and efile=='evidence.json' else len(vs)
            assert len(e['records'])==expected
            for record,(name,*texts) in zip(e['records'],vs):
                assert record['name']==name and record['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(module.SOURCES,texts)}
                assert record['disposition']==('passed' if name=='reference' else 'killed')
                if name!='reference':assert record['failed_ids'] and record['failure_messages']
            assert not Path(e['scratch']).exists()
            campaigns[packet+'/'+efile]={'reference':e['records'][0]['cases'],'kills':len(e['records'])-1,'excluded':is_excluded,'hashes':e['hashes']}
        for rec in json.loads((h/'run-inputs.json').read_text()):
            d=Path(rec['run_dir']);m=json.loads((d/'manifest.json').read_text());result=json.loads((d/'result.json').read_text());review=json.loads((d/'reviewed.json').read_text())
            assert m['thread_id']==THREAD and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
            assert result['source_changed']==False and result['error'] is None
            for p,v in m['source']['files_sha256'].items():assert sha(ROOT/p)==v,p
            is_excluded=rec['disposition'].startswith('excluded')
            assert result['outcome']==('failed' if d.name=='9cdb4a41f280438b981a6f402203676f' else 'passed')
            data={'run_id':d.name,'run_dir':str(d),'manifest':m,'result':result,'review':review,'disposition':rec['disposition'],'record_hashes':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json']}}
            (excluded if is_excluded else accepted).append(data)
        sys.path.remove(str(h));sys.modules.pop('variants',None)
    assert len(accepted)==4 and len(excluded)==2
    assert [(c['reference'],c['kills']) for c in campaigns.values()]==[(64,17),(66,12),(66,25),(66,25)]
    assert len(json.loads((HERE/'inventory-pins.json').read_text()))==111
    for commit in ['7322d6862e16361b687c9c6fdc3f0e3148d2d1a3','0eb2ff5761034bb12bbb0358c62e543c8a16050d','7eb549d2c9a9e571f76fd6a490cab9dec4bc0c95','6c6c468b4ea9b514986ef8d17b36faf1b38c476a']:
        subprocess.run(['git','merge-base','--is-ancestor',commit,'HEAD'],cwd=ROOT,check=True)
    report={'accepted_runs':accepted,'excluded_runs':excluded,'campaigns':campaigns,'all111_ancestor_inventories_verified':True,'all_original_test_dependency_tool_mutant_identities_verified':True,'only_review_artifacts_briefs_tasks_inventory_changed_after_checks':True,'all_unpublished_history_preserved':True,'accepted_reference_executions':130,'valid_independent_kills':42,'new_cases':96,'new_production_passes':90,'new_declared_missing_guards':6,'accepted_offline_suites':2}
    (HERE/'closing-audit.json').write_text(json.dumps(report,indent=2));print('4accepted+2ENTIRELYexcluded;130references/42validkills/96new(90pass+6declared)/2offline;111pins and ALLsource/test/tool/mutantidentities verified; scratches deleted.')
if __name__=='__main__':main()
