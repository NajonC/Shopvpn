"""Observation only: no limit changes, GC, close calls, test changes or result rewriting."""
import os,json,resource,time
from pathlib import Path
import pytest
stream=open(os.environ['BATCH88_FD_LOG'],'x',buffering=1)
previous={}
def observe(phase,node=None):
    global previous
    record={'phase':phase,'node':node,'pid':os.getpid(),'time_ns':time.time_ns(),'nofile':resource.getrlimit(resource.RLIMIT_NOFILE)}
    try:
        current={}
        for fd in os.listdir('/proc/self/fd'):
            try:current[fd]=os.readlink('/proc/self/fd/'+fd)
            except FileNotFoundError:pass
        record.update(count=len(current),added={f:t for f,t in current.items() if previous.get(f)!=t},removed={f:t for f,t in previous.items() if f not in current or current[f]!=t})
        previous=current
    except OSError as exc:record['observation_error']=repr(exc)
    stream.write(json.dumps(record)+'\n')
observe('module_import')
@pytest.hookimpl(hookwrapper=True,tryfirst=True)
def pytest_runtest_protocol(item,nextitem):
    observe('before',item.nodeid)
    yield
    observe('after',item.nodeid)
def pytest_sessionstart(session):
    stream.write(json.dumps({'phase':'session_start','limits_text':Path('/proc/self/limits').read_text(),'cgroup':Path('/proc/self/cgroup').read_text(),'argv':__import__('sys').argv})+'\n')
def pytest_sessionfinish(session,exitstatus):observe('session_finish')
