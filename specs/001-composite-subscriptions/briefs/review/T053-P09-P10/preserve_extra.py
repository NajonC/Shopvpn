"""Extend preserved T050 indexes with later accepted raw external diagnostics."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
seen={}
for name in ['T052-P09-P10','T052-P11-P12','T053-P01-P02','T053-P03-P04','T053-P05-P06','T053-P07-P08']:
    prior=HERE.with_name(name);saved=prior/'saved-diagnostics.json'
    if saved.exists():
        index=read(saved)
        for n,h in index['files'].items():
            p=Path(index.get('path',index.get('diagnostics')))/n;assert sha(p)==h,p;seen[str(p)]=h
    mutation=prior/'mutation-evidence.json'
    if mutation.exists():
        record=read(mutation);logs=Path(record['logs'])
        rows=record['records']+([record['prechange']] if 'prechange' in record else [])
        for row in rows:
            for suffix,key in [('xml','junit_sha256'),('log','log_sha256')]:
                if key in row:
                    p=logs/(row['name']+'.'+suffix);assert sha(p)==row[key],p;seen[str(p)]=row[key]
result={'later_accepted_external_files_rehashed':len(seen),'later_accepted_external_bytes':sum(Path(p).stat().st_size for p in seen),'mismatches':[],'files':seen}
(HERE/'prior-external-preservation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='files'}))
