"""Execute ORIGINAL packet tools unchanged in an exact source-only historical snapshot.
Only read-only Git enumeration/revision is supplied from recorded Git metadata;
all original test/reference/mutation logic and subprocess execution stay unchanged.
Outputs are copied to a new additive destination, never original evidence paths.
"""
from pathlib import Path
import datetime,hashlib,importlib.util,json,os,shutil,subprocess,sys,tempfile,types
from runtime_identity import observe
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent
BASE=Path('/home/nojan/.local/state/shopvpn-batch91-runtime-20261203')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    packet,kind=sys.argv[1:];assert packet in ('P31','P32') and kind in ('campaign','full')
    dest=HERE/packet/kind;dest.mkdir(parents=True,exist_ok=True);assert not (dest/'execution.json').exists()
    orig=ROOT/'specs/001-composite-subscriptions/briefs/review'/('T050-R-'+packet)
    old= json.loads((orig/('evidence.json' if kind=='campaign' else 'full-inputs.json')).read_text())
    oldrun=json.loads((orig/('accepted-campaign.json' if kind=='campaign' else 'full-run-review.json')).read_text())['run_id']
    manifest=json.loads((Path.home()/'.local/state/shopvpn-verification'/oldrun/'manifest.json').read_text());revision=manifest['source']['revision']
    enumeration=[p for p in subprocess.check_output(['git','ls-tree','-rz','--name-only',revision],cwd=ROOT).decode().split('\0') if p]
    baseline=json.loads((BASE/'runtime-baseline.json').read_text());begin=observe();(dest/'runtime-begin.json').write_text(json.dumps(begin,indent=2)+'\n');assert begin['identity']==baseline['identity'],'runtime changed since stable entry observation'
    before={p:sha(ROOT/p) for p in old['inputs']};assert before==old['inputs'],'original tested source/tool inputs changed'
    # Original campaign fingerprint included its then-existing *.py tools; full
    # fingerprint was its exact executable export. No later P32 additions enter P31.
    pins=dict(old['inputs']);tool='verify.py' if kind=='campaign' else 'full.py'
    assert str((orig/tool).relative_to(ROOT)) in pins
    record={'packet':packet,'kind':kind,'original_run_id':oldrun,'original_source_revision':revision,'current_checkout_revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'original_inputs':pins,'original_interpreter_sha256':old['interpreter_sha256'],'original_tool_sha256':sha(orig/tool),'metadata_enumeration_sha256':hashlib.sha256('\0'.join(enumeration).encode()).hexdigest(),'driver_sha256':sha(Path(__file__)),'identity_tool_sha256':sha(HERE/'runtime_identity.py'),'runtime_baseline_sha256':sha(BASE/'runtime-baseline.json'),'allowed_adaptations':['new owned source-only snapshot from exact recorded file hashes','read-only original git ls-files and revision metadata supplied to unchanged tool','new additive output destination','new external runtime identity observations'],'metadata_calls':[],'new_unique_coverage_credit':0}
    code=1
    try:
        with tempfile.TemporaryDirectory(prefix=f'batch91-current-{packet}-{kind}-snapshot-') as name:
            owned=Path(name);snapshot=owned/'source';snapshot.mkdir();record['snapshot']=str(owned)
            for rel,value in pins.items():
                source=ROOT/rel;target=snapshot/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);assert sha(target)==value
            packetdir=snapshot/orig.relative_to(ROOT)
            # full.py does not import variants; campaign requires the exact original
            # variants and its previously tracked dependency tools, all in pins.
            sys.path.insert(0,str(packetdir));spec=importlib.util.spec_from_file_location('original_packet_tool',packetdir/tool);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            assert sha(packetdir/tool)==record['original_tool_sha256']
            real_check_output=subprocess.check_output
            def metadata(command,*args,**kwargs):
                if command==['git','ls-files','-z']:
                    assert Path(kwargs['cwd'])==snapshot;record['metadata_calls'].append({'command':command,'cwd':str(snapshot),'resolved_revision':revision});return ('\0'.join(enumeration)+'\0').encode()
                if command==['git','rev-parse','HEAD']:
                    record['metadata_calls'].append({'command':command,'resolved_revision':revision});return revision+'\n'
                return real_check_output(command,*args,**kwargs)
            proxy=types.SimpleNamespace(**{k:getattr(subprocess,k) for k in dir(subprocess)});proxy.check_output=metadata;module.subprocess=proxy
            saved_cwd=Path.cwd();os.chdir(snapshot)
            try:module.main();code=0
            finally:
                os.chdir(saved_cwd)
                for f in ('evidence.json','production-failures.json') if kind=='campaign' else ('full-inputs.json','offline-review.json','offline-failures.json'):
                    if (packetdir/f).exists():shutil.copyfile(packetdir/f,dest/f)
                produced=json.loads((dest/('evidence.json' if kind=='campaign' else 'full-inputs.json')).read_text())
                assert produced['inputs']==pins,'reconstructed original source membership/hash mismatch'
                record['generated_outputs']={f.name:sha(f) for f in dest.iterdir() if f.is_file() and f.name not in ('execution.json','runtime-end.json')}
                record['actual_commands']=[r['command'] for r in produced['records']] if kind=='campaign' else [produced['command']]
                record['exact_original_inputs_verified']=True
        record['snapshot_cleaned']=not owned.exists()
        assert all(sha(ROOT/p)==value for p,value in pins.items()),'shared original inputs changed'
    finally:
        end=observe();(dest/'runtime-end.json').write_text(json.dumps(end,indent=2)+'\n');record.update(runtime_identity_begin=begin['identity_sha256'],runtime_identity_end=end['identity_sha256'],runtime_stable=begin['identity']==end['identity']==baseline['identity'],exit_code=code,finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());(dest/'execution.json').write_text(json.dumps(record,indent=2)+'\n')
        assert record['runtime_stable'],'runtime changed during current check'
    assert code==0
if __name__=='__main__':main()
