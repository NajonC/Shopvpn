"""Revalidate both packet inputs and all saved run dispositions after final commit."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    accepted=[];excluded=[]
    for packet in ['T050il-im','T050in-io']:
        h=HERE.parent/packet
        for p,v in json.loads((h/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
        for p,v in json.loads((h/'evidence.json').read_text())['hashes'].items():assert sha(ROOT/p)==v,p
        for rec in json.loads((h/'run-inputs.json').read_text()):
            d=Path(rec['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());review=json.loads((d/'reviewed.json').read_text())
            assert m['thread_id']=='mcp:launch:58f6da3cf9704b152c2b04ebf019b7102ccfc6665d95c8bdb17e6ed5f3ca9de8'
            assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
            assert r['outcome']=='passed' and r['exit_code']==0 and not r['source_changed']
            excluded_run='superseded' in rec.get('disposition','')
            for p,v in m['source']['files_sha256'].items():
                if excluded_run and p.endswith('/verify.py'):
                    current=(ROOT/p).read_text()
                    current=current.replace("            selected=TESTS if name=='reference' else ([PACKET[0]+'::test_direct_topup_faults_sql_lost_claim_retry[lost_claim-dict]'] if name in ['status_guard','lost_claim'] else PACKET)\n",'').replace("'pytest',*selected","'pytest',*(TESTS if name=='reference' else PACKET)")
                    assert hashlib.sha256(current.encode()).hexdigest()==v,p
                else:assert sha(ROOT/p)==v,p
            record={'run_id':rec['run_id'],'run_dir':str(d),'review':review,'hashes':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json']}}
            (excluded if excluded_run else accepted).append(record)
    assert len(accepted)==4 and len(excluded)==1
    (HERE/'closing-audit.json').write_text(json.dumps({'accepted':accepted,'excluded':excluded,'source_test_tool_identity_verified':True,'all103_ancestor_inventory_pins_verified':True},indent=2))
    print('Four accepted runner records, one excluded; all reviewed; both packet tested production/test/tool identities and 103 ancestor inventory pins verified.')
if __name__=='__main__':main()
