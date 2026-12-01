"""Observe real child outcomes/final SQL after the unchanged atomicity test."""
import dataclasses,json,os
from pathlib import Path
import pytest
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    if item.name!='test_two_writer_processes_lose_no_update':
        yield;return
    module=item.module;original=module.run_processes;records=[]
    def observe(*a,**kw):
        actual=original(*a,**kw);records.extend(dataclasses.asdict(r) for r in actual);return actual
    module.run_processes=observe
    outcome=yield
    module.run_processes=original
    path=item.funcargs['wal_db']
    data={'children':records,'counter':module.scalar(path,'SELECT n FROM counter WHERE id=1'),'effects':module.scalar(path,'SELECT COUNT(*) FROM effects'),'error':repr(outcome.excinfo[1]) if outcome.excinfo else None}
    Path(os.environ['SHOPVPN_REPAIR_OBSERVATION']).write_text(json.dumps(data,indent=2)+'\n')
