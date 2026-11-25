"""Observational profiling only: no wrappers, awaits, tasks or source mutations.

Python coroutine call/return events are resume/suspend segments, not necessarily
whole async-call spans. Instrumentation has overhead and can change timing.
"""
import asyncio,json,os,sys,threading,time,faulthandler,traceback
from pathlib import Path
import pytest
TARGET='tests/characterization/test_order_approval.py::test_web_returns_before_delivery_and_a_lost_task_is_never_resent'
EVENTS=[];PHASES=[];DROPPED=0;ACTIVE=False;LIMIT=20000
NAMES={'scenario','web_approve','held_photo','api_approve_order','get_order','claim_order','take_unused_configs','approve_order','log_admin_action','reward_referrer_if_first_purchase','check_and_notify_low_stock','notify_user','tg_send','_get_conn','_connect','wait_for','send_message','send_photo','deliver_config_to_user_web','get_current_admin','require_permission','get_product','get_user'}
def stamp():return {'wall':time.perf_counter(),'process_cpu':time.process_time(),'thread_cpu':time.thread_time(),'thread_id':threading.get_ident()}
def observe(frame,event,arg):
    global DROPPED
    if not ACTIVE:return
    name=frame.f_code.co_name;filename=frame.f_code.co_filename
    py=event in ('call','return') and name in NAMES and (filename.startswith(os.getcwd()+os.sep) or (name=='wait_for' and '/asyncio/' in filename))
    owner=getattr(arg,'__self__',None) if event in ('c_call','c_return','c_exception') else None
    c=event in ('c_call','c_return','c_exception') and type(owner).__module__=='sqlite3' and getattr(arg,'__name__','') in ('execute','executemany','commit','rollback')
    if not (py or c):return
    if len(EVENTS)>=LIMIT:DROPPED+=1;return
    value=stamp();value.update(event=event,function=name if py else 'sqlite3.'+arg.__name__,file=filename,line=frame.f_lineno,coroutine=bool(frame.f_code.co_flags&0x80))
    if py and value['coroutine']:
        try:
            task=asyncio.current_task()
            if task is not None:value['async_task']={'id':id(task),'name':task.get_name(),'coroutine':getattr(task.get_coro(),'__qualname__',type(task.get_coro()).__name__)}
        except RuntimeError:pass
    EVENTS.append(value)
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item):
    if item.nodeid!=TARGET:
        yield
        return
    before=stamp();yield;PHASES.append({'phase':'setup','nodeid':item.nodeid,'start':before,'end':stamp()})
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    global ACTIVE
    if item.nodeid!=TARGET:
        yield
        return
    before=stamp();old=sys.getprofile();old_thread=threading.getprofile();ACTIVE=True
    sys.setprofile(observe);threading.setprofile(observe)
    stacks=(Path(os.environ['SHOPVPN_DIAGNOSTIC_TRACE']).parent/'named-case-thread-stacks.log').open('xb')
    faulthandler.dump_traceback_later(3,repeat=False,file=stacks,exit=False)
    try:yield
    finally:
        faulthandler.cancel_dump_traceback_later();stacks.close()
        ACTIVE=False;sys.setprofile(old);threading.setprofile(old_thread)
        PHASES.append({'phase':'call','nodeid':item.nodeid,'start':before,'end':stamp()})
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item):
    if item.nodeid!=TARGET:
        yield
        return
    before=stamp();yield;PHASES.append({'phase':'teardown','nodeid':item.nodeid,'start':before,'end':stamp()})
def pytest_sessionfinish(session,exitstatus):
    Path(os.environ['SHOPVPN_DIAGNOSTIC_TRACE']).write_text(json.dumps({'observational_only':True,'limitations':['profiling overhead may change timing','Python coroutine events represent resumed segments and suspension/final return','only the named case is profiled in its unchanged original suite partition;profiling overhead may affect reproduction','no function arguments/SQL statements/secrets captured'],'exitstatus':int(exitstatus),'phases':PHASES,'events':EVENTS,'dropped_events':DROPPED,'remaining_threads':[{'name':t.name,'ident':t.ident,'daemon':t.daemon} for t in threading.enumerate()]},indent=2)+'\n')

def pytest_runtest_makereport(item,call):
    if item.nodeid==TARGET and call.excinfo is not None:
        output=Path(os.environ['SHOPVPN_DIAGNOSTIC_TRACE']).parent
        detail=''.join(traceback.format_exception(call.excinfo.type,call.excinfo.value,call.excinfo.tb))
        (output/('named-case-'+call.when+'-full-traceback.txt')).write_text(detail)
