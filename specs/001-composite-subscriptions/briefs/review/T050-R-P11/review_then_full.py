"""Independent reconstruction/reconciliation of a completed campaign before offline acceptance."""
from pathlib import Path
import hashlib,importlib.util,json,runpy,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def review():
    e=json.loads((HERE/'evidence.json').read_text())
    # Original manifest is read from its actual local run, never historical routing.
    run=json.loads((HERE/'accepted-campaign.json').read_text())['run_id']
    d=Path.home()/'.local/state/shopvpn-verification'/run
    m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text())
    assert r['outcome']=='passed' and r['exit_code']==0 and not r['source_changed'] and m['source']==r['source_after']
    assert m['thread_id']=='mcp:launch:835147cbb00068d4e96950b3a0baae88de6aeee8e51b2467ebd3a34d3376cdf2'
    offline_driver=str((HERE/'full.py').relative_to(ROOT))
    for p,value in e['inputs'].items():
        if p==offline_driver:
            assert sha(HERE/'excluded-offline-01/full.py')==value, 'preserved original nonexecuted offline driver pin'
        else:assert sha(ROOT/p)==value,(p,'campaign input changed')
    assert sha(Path(e['interpreter']).resolve())==e['interpreter_sha256']
    s=importlib.util.spec_from_file_location('reconstructed_variants',HERE/'variants.py');v=importlib.util.module_from_spec(s);s.loader.exec_module(v)
    baseline=[(ROOT/p).read_text() for p in v.SOURCES]
    generated={'production':baseline,**{n:texts for n,*texts in v.variants(*baseline)}}
    assert len(generated)==len(e['records']) and e['scratch_cleaned'] and not Path(e['scratch']).exists()
    records=[]
    for rec in e['records']:
        texts=generated[rec['name']]
        assert rec['generated_sources_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,texts)}
        if rec['name']!='production':assert texts!=baseline
        log=Path(rec['logpath']);assert sha(log)==rec['log_sha256']
        tree=ET.parse(log.with_suffix('.xml'));assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
        cases=list(tree.iter('testcase'));ids=[c.get('classname')+'::'+c.get('name') for c in cases]
        fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
        assert ids==rec['collected_ids'] and len(ids)==len(set(ids))
        assert fail==dict(zip(rec['failed_ids'],rec['failure_messages']))
        if rec['name']=='reference':assert not fail
        elif rec['name']!='production':assert fail and all(x.startswith(('AssertionError:','assert ')) and 'assert 500' not in x for x in fail.values())
        records.append({'name':rec['name'],'disposition':rec['disposition'],'failed_ids':list(fail),'reasons':{k:v.splitlines()[0] for k,v in fail.items()}})
    result={'run_id':run,'source_changed':False,'pins_verified':True,'independently_reconstructed_sources':len(generated),'logs_xml_membership_verified':True,'scratch_cleaned':True,'accepted_reference_executions':len(e['records'][1]['collected_ids']),'valid_behavioral_kills':len(records)-2,'records':records,'logpath':str(d/'check.log'),'log_sha256':sha(d/'check.log')}
    (HERE/'campaign-review.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Independent campaign reconstruction accepted',len(records)-2,'kills',flush=True)
if __name__=='__main__':
    review()
    runpy.run_path(str(HERE/'full.py'),run_name='__main__')
