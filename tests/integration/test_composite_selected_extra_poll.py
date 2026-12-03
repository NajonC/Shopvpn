"""R50: one real bounded poll tick admits before its own per-invoice cache."""
import asyncio
from types import SimpleNamespace
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import extra_gateway_payment as egp
from tests.integration.test_composite_selected_extra_request_sql import request_sql,seed,rows,add,BUYER,Clock
from tests.integration.test_composite_selected_extra_payable import non_invoice
from tests.integration.test_composite_ai_catalog_legacy import dump
MODES=('protected','legacy','unrelated_order','wallet_collision','unrelated_request','nonfixed')

@pytest.mark.parametrize('mode',MODES)
def test_selected_extra_poll(request_sql,monkeypatch,mode,caplog):
    c=request_sql;db=c.db;seed(c,mode)
    if mode=='nonfixed':
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?",(c.selected,))
            conn.execute("UPDATE reseller_requests SET supply_model='volume_credit',volume_gb=10 WHERE id=?",(c.rid,))
    fresh=dict(created='2026-12-03 12:00:00',updated='2026-12-03T12:00:00')
    chosen=add(c,'wallet_topup' if mode=='wallet_collision' else 'reseller_request',c.rid,**fresh)
    allowed=add(c,'reseller_request',c.allowed,**fresh)
    db.add_or_update_user(BUYER+1,'other','Other');other_ref=db.create_topup(BUYER+1,900)
    wallet=add(c,'wallet_topup',other_ref,**fresh)
    with db._get_conn() as conn:conn.execute('UPDATE extra_gateway_invoices SET user_id=? WHERE id=?',(BUYER+1,wallet))
    stars=add(c,'wallet_topup',c.rid,gateway='tgstars',**fresh)
    stale=add(c,'wallet_topup',c.rid)
    terminal=add(c,'wallet_topup',c.rid,'completed',updated='2026-11-01T00:00:00')
    before=rows(c);snapshot=dump(db);expired={i:dict(r) for i,r in before.items()};expired[stale].update(status='expired',updated_at=Clock.utcnow().isoformat());after={i:r for i,r in expired.items() if i!=terminal}
    events=[];coro=None
    def cache():return dict(coro.cr_frame.f_locals['last_checked'])
    for method,label in [('expire_stale_extra_invoices','expire'),('purge_old_extra_invoices','purge'),('list_open_extra_invoices','list')]:
        real=getattr(db,method)
        def observed(*a,_real=real,_label=label,**kw):
            result=_real(*a,**kw);events.append((_label,a,kw,rows(c)))
            # Real SQL supplies this batch. This seam is intentionally permissive if a
            # reused SQL guard later removes chosen: poll's independent binding must hold.
            if _label=='list':
                selected=[db.get_extra_invoice(i) for i in (chosen,allowed,wallet)]
                assert [r['id'] for r in result]==[chosen,allowed,wallet] or [r['id'] for r in result]==[allowed,wallet]
                return selected
            return result
        monkeypatch.setattr(db,method,observed)
    class Bot:
        async def send_message(self,uid,text,**kw):events.append(('send',uid,text,kw,cache(),rows(c)))
    bot=Bot()
    async def process(dbarg,botarg,invoice):
        events.append(('process',dbarg is db,botarg is bot,dict(invoice),cache(),rows(c)));return 'verified_now','delivery:'+str(invoice['id'])
    async def stop(interval):events.append(('sleep',interval,cache(),rows(c)));raise asyncio.CancelledError
    monkeypatch.setattr(egp,'process_invoice',process);monkeypatch.setattr(egp.asyncio,'get_running_loop',lambda:SimpleNamespace(time=lambda:100.0));monkeypatch.setattr(egp.asyncio,'sleep',stop)
    coro=egp.poll_loop(bot,db,17)
    with pytest.raises(asyncio.CancelledError):asyncio.run(coro)
    assert rows(c)==after and non_invoice(dump(db))==non_invoice(snapshot),'bounded poll real housekeeping changes only exact eligible stale and terminal rows'
    assert events[:3]==[('expire',(),{},expired),('purge',(7,),{},after),('list',(100,),{},after)],'bounded poll real expire purge7 list100 order and exact SQL outcomes'
    processes=[e for e in events if e[0]=='process'];sends=[e for e in events if e[0]=='send'];sleeps=[e for e in events if e[0]=='sleep']
    eligible=[allowed,wallet] if mode=='protected' else [chosen,allowed,wallet]
    assert [e[3]['id'] for e in processes]==eligible and len(sleeps)==1 and sleeps[0][1]==17,'selected poll admission before processor and bounded continuation'
    expected_cache={};expected_tail=[]
    if mode=='protected':
        refusals=[e for e in sends if 'composite' in e[2].lower()]
        assert len(refusals)==1 and refusals[0][1]==BUYER and refusals[0][3]=={} and refusals[0][4]=={},'explicit selected poll refusal before protected cache insertion'
        assert 'remote-' not in refusals[0][2]+caplog.text
        expected_tail.append(refusals[0])
    for ident in eligible:
        expected_cache[ident]=100.0
        expected_tail.extend([('process',True,True,after[ident],dict(expected_cache),after),('send',after[ident]['user_id'],'delivery:'+str(ident),{},dict(expected_cache),after)])
    expected_tail.append(('sleep',17,dict(expected_cache),after))
    assert events[3:]==expected_tail,'selected poll exact invoice cache before processor then exact buyer send and final cache'
    assert sleeps[0][2]==expected_cache and chosen not in (set(expected_cache) if mode=='protected' else set()),'selected poll protected cache remains untouched at tick exit'
