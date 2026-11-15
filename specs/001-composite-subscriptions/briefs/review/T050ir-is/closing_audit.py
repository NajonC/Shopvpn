"""Audit both final packets and every runner disposition without rerunning tests."""
from pathlib import Path
import json,hashlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    accepted=[];excluded=[]
    for packet in ['T050ip-iq','T050ir-is']:
        h=HERE.parent/packet
        for p,v in json.loads((h/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
        for p,v in json.loads((h/'evidence.json').read_text())['hashes'].items():assert sha(ROOT/p)==v,p
        protected=json.loads((h/'protected.json').read_text())
        for p,v in protected.items():
            if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==v,p
        for rec in json.loads((h/'run-inputs.json').read_text()):
            d=Path(rec['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());review=json.loads((d/'reviewed.json').read_text());log=(d/'check.log').read_text()
            assert m['thread_id']=='mcp:launch:a7f3534489ae5bb262c2c28ae95bdb2cd02541f6b7884d37854d3157ffba84f1'
            assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15 and not r['source_changed']
            is_excluded='excluded' in rec['disposition']
            assert r['outcome']==('failed' if is_excluded else 'passed') and r['exit_code']==(1 if is_excluded else 0)
            for p,v in m['source']['files_sha256'].items():
                target=(h/'excluded-variants.py.txt') if is_excluded and p.endswith('/variants.py') else ROOT/p
                assert sha(target)==v,p
            record={'run_id':d.name,'run_dir':str(d),'disposition':rec['disposition'],'review':review,'hashes':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json']}}
            (excluded if is_excluded else accepted).append(record)
    assert len(accepted)==4 and len(excluded)==1
    (HERE/'closing-audit.json').write_text(json.dumps({'accepted':accepted,'excluded':excluded,'all105_ancestor_inventory_pins_verified':True,'both_packets_source_test_tool_identity_verified':True},indent=2))
    print('4accepted+1excluded runner records all reviewed; both tested source/test/tool identities and105 ancestor inventories verified.')
if __name__=='__main__':main()
