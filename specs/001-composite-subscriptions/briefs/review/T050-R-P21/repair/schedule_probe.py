"""Auxiliary timing-helper probe; exported only into review scratch, no R primary."""
import json,os,threading
from pathlib import Path
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_order_approval import shop,stock_order,hold_first_two

def test_real_reads_finish_before_barrier_release_and_claim(shop,monkeypatch):
    stock_order(shop);events=[];lock=threading.Lock();real_barrier=threading.Barrier
    get=shop.db.get_order;claim=shop.db.claim_order
    def read(*a,**kw):
        row=get(*a,**kw)
        with lock:events.append(('read',threading.get_ident(),row['status']))
        return row
    def claimed(*a,**kw):
        with lock:events.append(('claim',threading.get_ident()))
        result=claim(*a,**kw)
        with lock:events.append(('claimed',threading.get_ident(),result))
        return result
    class Barrier:
        def __init__(self,*a,**kw):self.actual=real_barrier(*a,**kw)
        def wait(self):
            with lock:events.append(('barrier_enter',threading.get_ident()))
            result=self.actual.wait()
            with lock:events.append(('barrier_exit',threading.get_ident()))
            return result
    monkeypatch.setattr(threading,'Barrier',Barrier)
    monkeypatch.setattr(shop.db,'get_order',read);monkeypatch.setattr(shop.db,'claim_order',claimed)
    hold_first_two(monkeypatch,shop.db,'get_order');errors=[]
    def actor():
        try:
            row=shop.db.get_order(1)
            with lock:events.append(('returned',threading.get_ident(),row['status']))
            shop.db.claim_order(1)
        except BaseException as exc:errors.append(repr(exc))
    threads=[threading.Thread(target=actor) for _ in range(2)]
    for thread in threads:thread.start()
    for thread in threads:thread.join(10)
    if os.environ.get('T015_TRACE_FILE'):Path(os.environ['T015_TRACE_FILE']).write_text(json.dumps({'events':events,'errors':errors},indent=2)+'\n')
    assert not errors and not any(t.is_alive() for t in threads),'real helper completes both readers without error'
    reads=[(i,e) for i,e in enumerate(events) if e[0]=='read'];barriers=[(i,e) for i,e in enumerate(events) if e[0]=='barrier_enter'];claims=[(i,e) for i,e in enumerate(events) if e[0]=='claim']
    assert len(reads)==len(barriers)==len(claims)==2,'exactly two actual reads, barrier entries and claim attempts'
    assert all(any(i<j and e[1]==b[1] for i,e in reads) for j,b in barriers),'each actual SQL read precedes its barrier entry'
    assert max(i for i,e in reads)<min(i for i,e in claims),'both actual reads complete before either real claim'
    assert [e[2] for i,e in reads]==['pending','pending'],'both callers captured pending snapshots'
    assert sorted(e[2] for e in events if e[0]=='claimed')==[False,True],'only one actual SQL claim succeeds'
