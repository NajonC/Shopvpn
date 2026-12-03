"""Read-only runtime identity: interpreter, stdlib sources/binaries, linked libraries, dpkg, freeze."""
from pathlib import Path
import datetime,hashlib,json,subprocess,sys,sysconfig,re
import _ssl,_sqlite3,_hashlib,zlib
EXPECTED='6aadb2fdb67d93edade833a074619e6be6b060d25ef47b0cebb6f0aa952bd410'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def observe():
    exe=Path(sys.executable).resolve();stdlib=Path(sysconfig.get_path('stdlib')).resolve();files={}
    for p in sorted(stdlib.rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo'):
            files[str(p.relative_to(stdlib))]={'sha256':sha(p),'bytes':p.stat().st_size,'symlink':str(p.readlink()) if p.is_symlink() else None}
    linked=set()
    for p in [exe]+[Path(m.__file__) for m in (_ssl,_sqlite3,_hashlib,zlib) if hasattr(m,'__file__')]:
        out=subprocess.check_output(['/usr/bin/ldd',str(p)],text=True)
        linked|={Path(x).resolve() for x in re.findall(r'(/[^\s()]+)',out) if Path(x).is_file()}
    packages=['python3.12','python3.12-minimal','python3.12-venv','libpython3.12-minimal','libpython3.12-stdlib','libpython3.12t64','libc6','libssl3t64','libsqlite3-0']
    versions=subprocess.check_output(['dpkg-query','-W','-f=${binary:Package}\t${Version}\t${db:Status-Abbrev}\n',*packages],text=True)
    freeze=subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True)
    identity={'interpreter':str(exe),'interpreter_sha256':sha(exe),'python_version':sys.version,'ssl_version':_ssl.OPENSSL_VERSION,'sqlite_version':_sqlite3.sqlite_version,'zlib_runtime_version':zlib.ZLIB_RUNTIME_VERSION,'extension_locations':{m.__name__:getattr(m,'__file__','<built-in>') for m in (_ssl,_sqlite3,_hashlib,zlib)},'stdlib_root':str(stdlib),'stdlib_files':files,'stdlib_file_count':len(files),'stdlib_content_sha256':hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest(),'excluded_generated_files':['__pycache__','*.pyc','*.pyo'],'linked_runtime_libraries':{str(p):sha(p) for p in sorted(linked)},'dpkg_query_command':['dpkg-query','-W','-f=${binary:Package}\t${Version}\t${db:Status-Abbrev}\n',*packages],'runtime_package_versions':versions,'dependency_freeze':freeze,'dependency_freeze_sha256':hashlib.sha256(freeze.encode()).hexdigest()}
    assert identity['interpreter_sha256']==EXPECTED,identity['interpreter_sha256']
    return {'observed_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'identity_sha256':hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest(),'identity':identity}
if __name__=='__main__':print(json.dumps(observe(),indent=2))
