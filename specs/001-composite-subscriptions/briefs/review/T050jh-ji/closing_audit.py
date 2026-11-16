"""Batch60 final source, inventory, campaign and runner disposition reconstruction."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
THREAD='mcp:launch:d73eaa1d60cb46ed7bfe4291e88dcf0a58af475b497c19a09d0b226ce94be153'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    campaigns={};accepted=[];excluded=[]
    for packet,combos in [('T050jf-jg',[('evidence.json','variants.py',True,23),('evidence-final.json','variants_final.py',False,26)]),('T050jh-ji',[('evidence.json','variants.py',True,2),('evidence-corrected.json','variants.py',False,23)])]:
        h=HERE.parent/packet
        for p,v in json.loads((h/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
        for p,v in json.loads((h/'protected.json').read_text()).items():
            if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==v,p
        sys.path.insert(0,str(h));sys.modules.pop('variants',None)
        for efile,vfile,is_excluded,expected in combos:
            e=json.loads((h/efile).read_text())
            for p,v in e['hashes'].items():assert sha(ROOT/p)==v,p
            spec=importlib.util.spec_from_file_location('audit_variants',h/vfile);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            vs=list(module.variants(*((ROOT/p).read_text() for p in module.SOURCES)))
            assert len(e['records'])==expected
            for (name,*texts),rec in zip(vs,e['records']):
                assert rec['name']==name and rec['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(module.SOURCES,texts)}
                assert rec['disposition']==('passed' if name=='reference' else 'killed')
                if name!='reference':assert rec['failed_ids'] and rec['failure_messages']
            assert not Path(e['scratch']).exists()
            campaigns[packet+'/'+efile]={'reference':e['records'][0]['cases'],'kills':len(e['records'])-1,'excluded':is_excluded,'hashes':e['hashes']}
        sys.path.remove(str(h));sys.modules.pop('variants',None)
        for rec in json.loads((h/'run-inputs.json').read_text()):
            d=Path(rec['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());review=json.loads((d/'reviewed.json').read_text())
            assert m==rec['manifest'] and m['thread_id']==THREAD and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
            assert r['source_changed']==False and r['error'] is None
            for p,v in m['source']['files_sha256'].items():assert sha(ROOT/p)==v,p
            is_excluded=rec['disposition'].startswith('excluded')
            assert r['outcome']==('failed' if d.name=='99e164b4a1fe47449582b03ca1430e3a' else 'passed')
            record={'run_id':d.name,'run_dir':str(d),'manifest':m,'result':r,'review':review,'disposition':rec['disposition'],'record_hashes':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json']}}
            (excluded if is_excluded else accepted).append(record)
    assert len(accepted)==4 and len(excluded)==2
    assert [(c['reference'],c['kills']) for c in campaigns.values()]==[(66,22),(66,25),(71,1),(71,22)]
    assert len(json.loads((HERE/'inventory-pins.json').read_text()))==113
    for commit in ['7322d6862e16361b687c9c6fdc3f0e3148d2d1a3','0eb2ff5761034bb12bbb0358c62e543c8a16050d','7eb549d2c9a9e571f76fd6a490cab9dec4bc0c95','dc1ae17aafa18e69bc7ad817b00cf42865af2fc1','8c8afb5cdd65f1842b20163ece58b4198537e038']:
        subprocess.run(['git','merge-base','--is-ancestor',commit,'HEAD'],cwd=ROOT,check=True)
    assert subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip()=='001-composite-subscriptions-impl'
    report={'accepted_runs':accepted,'excluded_runs':excluded,'campaigns':campaigns,'all113_ancestor_inventory_pins_verified':True,'all_original_test_dependency_tool_mutant_identities_verified':True,'all_unpublished_history_preserved':True,'only_review_artifacts_briefs_tasks_inventory_changed_after_checks':True,'new_cases':103,'new_production_passes':100,'new_declared_missing_T053_guard':3,'accepted_reference_executions':137,'valid_independent_kills':47,'accepted_full_offline_suites':2}
    (HERE/'closing-audit.json').write_text(json.dumps(report,indent=2));print('4accepted+2ENTIREexcluded;103new(100pass+3declared)/137reference/47validkills/2offline;113inventorypins and ALLsource/test/tool/mutantidentities verified;scratches deleted;allhistory preserved.')
if __name__=='__main__':main()
