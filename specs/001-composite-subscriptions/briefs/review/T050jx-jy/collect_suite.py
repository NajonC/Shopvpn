"""Pin all offline collection IDs independently of execution and shard layout."""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
import pytest
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
class Collection:
    def pytest_collection_finish(self,session):
        ids=[];files={}
        for item in session.items:
            # Match pytest junit's module/class + test name convention.
            parts=item.nodeid.split('::')
            classname=parts[0][:-3].replace('/','.')
            if len(parts)>2:classname+='.'+'.'.join(parts[1:-1])
            identity=classname+'::'+parts[-1]
            ids.append(identity);files.setdefault(parts[0],[]).append(identity)
        assert len(ids)==len(set(ids))
        previous=json.loads((HERE.parent/'T050jv-jw/suite-layout.json').read_text())
        groups=previous['partitions']
        existing=set(sum(groups,[]))
        assert existing<=set(files)
        for path in sorted(set(files)-existing):groups[min(range(2),key=lambda i:sum(len(files[p]) for p in groups[i]))].append(path)
        assert set(sum(groups,[]))==set(files)
        (HERE/'suite-layout.json').write_text(json.dumps({'partitions':groups,'test_count':len(ids),'ids_sha256':hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest(),'partition_counts':[sum(len(files[p]) for p in g) for g in groups],'basis':'Full five-suite pytest collection independent of execution, no tests omitted or duplicated'},indent=2))
if __name__=='__main__':
    raise SystemExit(pytest.main(['tests/characterization','tests/unit','tests/contract','tests/integration','tests/acceptance','--network=deny','--collect-only','-q','-p','no:cacheprovider'],plugins=[Collection()]))
