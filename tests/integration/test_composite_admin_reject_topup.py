"""T050it/iu independent manual rejection: real lookup/SQL/audit/task scheduling."""
import asyncio
import sqlite3
from contextlib import contextmanager
import pytest
from fastapi import HTTPException
from tests._harness.legacy_web import load_admin_panel
from tests.integration.test_composite_direct_reject_topup import prepare as direct_prepare,selected,untouched
from tests.integration.test_composite_admin_topup import ADMIN,logs,assert_isolated
from tests.integration.test_composite_miniapp_wallet_stock_alerts import mini,BUYER
from tests.integration.test_composite_miniapp_plisio_topup import isolated
from tests.integration.test_composite_legacy_guards import as_row
REASON='یافت نشد یا قبلاً بررسی شده.'
NOTICE='⛔️ درخواست شارژ کیف پول شما رد شد.'

def prepare(m,mp,tmp_path,representation='dict',marker='composite',amount=1234,receipt=None,scenario='success'):
    direct_prepare(m,mp,marker,amount,receipt,scenario)
    old=m.db.get_topup
    def get(key,_old=old):
        row=_old(key)
        return as_row(dict(row),representation) if row else None
    mp.setattr(m.db,'get_topup',get)
    old_conn=m.db._get_conn
    @contextmanager
    def connection():
        with old_conn() as c:
            class Proxy:
                def execute(self,sql,args=()):
                    if sql.startswith('SELECT * FROM wallet_topups WHERE id='):
                        m.sql_events.append(('lookup_sql',sql,tuple(args)))
                        if m.fault=='lookup_sql':raise sqlite3.OperationalError('synthetic reject SQL fault')
                    return c.execute(sql,args)
            yield Proxy()
    mp.setattr(m.db,'_get_conn',connection)
    old=m.db.reject_topup
    def reject(key):
        m.events.append('reject_topup');m.args.append(('reject_topup',(key,),{}))
        if m.fault=='reject_topup':raise RuntimeError('synthetic reject fault')
        return old(key)
    mp.setattr(m.db,'reject_topup',reject)
    m.web=load_admin_panel(tmp_path);mp.setattr(m.web,'db',m.db)
    m.admin_args=[];m.admin_messages=[]
    old_log=m.db.log_admin_action
    def log(*args):
        m.events.append('log_admin_action');m.admin_args.append(args)
        if m.fault=='log_admin_action':raise RuntimeError('synthetic admin fault')
        return old_log(*args)
    mp.setattr(m.db,'log_admin_action',log)
    def token():
        m.events.append('token')
        if m.fault=='token':raise RuntimeError('synthetic admin fault')
        return 'synthetic-admin-token'
    async def send(token,chat,text):m.events.append('send');m.admin_messages.append((token,chat,text))
    mp.setattr(m.web,'_bot_token',token);mp.setattr(m.web,'tg_send',send)
    m.events.clear();m.args.clear();m.sql_events.clear()

def invoke(m):
    async def run():
        try:return await m.web.api_reject_topup(m.tid,admin=ADMIN)
        finally:await asyncio.sleep(0)
    m.error=None
    try:return asyncio.run(run())
    except Exception as e:m.error=e;return None

def expected_log(m):return (9001,'topup_reject',f'شارژ #{m.tid} رد شد (پنل وب - synthetic-owner)','topup',str(m.tid))

def repeat(m):
    m.fault=None;m.events.clear();m.sql_events.clear();m.admin_messages.clear();before=untouched(m);row=selected(m)
    assert invoke(m) is None and type(m.error) is HTTPException and m.error.status_code==400 and m.error.detail==REASON
    assert m.events==['get_topup'] and [x[0] for x in m.sql_events]==['lookup_sql']
    assert selected(m)==row and untouched(m)==before and not m.admin_messages

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('marker',[None,'legacy','composite'])
@pytest.mark.parametrize('amount',[1,1234])
@pytest.mark.parametrize('receipt',[None,'synthetic-receipt'])
def test_admin_reject_success_repeat(mini,monkeypatch,tmp_path,representation,marker,amount,receipt):
    m=mini;prepare(m,monkeypatch,tmp_path,representation,marker,amount,receipt)
    row=selected(m);before=isolated(m)
    assert invoke(m)=={'ok':True} and m.error is None
    assert m.events==['get_topup','reject_topup','log_admin_action','token','send']
    assert m.args==[('get_topup',(m.tid,),{}),('reject_topup',(m.tid,),{})]
    assert [x[0] for x in m.sql_events]==['lookup_sql','reject_sql','reject_commit']
    assert m.sql_events[0][2]==(m.tid,) and m.sql_events[1][2][1]==m.tid
    from datetime import datetime
    datetime.fromisoformat(m.sql_events[1][2][0]);assert m.sql_events[1][2][0]!=row['updated_at']
    assert selected(m)=={**row,'status':'rejected','updated_at':m.sql_events[1][2][0]}
    assert logs(m)==[expected_log(m)] and m.admin_args==[(9001,*expected_log(m)[1:4],m.tid)]
    assert m.admin_messages==[('synthetic-admin-token',BUYER,NOTICE)] and m.db.get_wallet_credit(BUYER)==777
    assert_isolated(m,before);repeat(m)

@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('scenario',['approved','rejected','processing','missing','get_topup','lookup_sql','reject_topup','reject_sql','reject_commit','lost_claim','disappeared','log_admin_action','token'])
def test_admin_reject_fault_retry(mini,monkeypatch,tmp_path,representation,scenario):
    m=mini;prepare(m,monkeypatch,tmp_path,representation,scenario=scenario);row=selected(m);before=isolated(m)
    assert invoke(m) is None
    refused=['approved','rejected','processing','missing','lost_claim','disappeared']
    if scenario in refused:assert type(m.error) is HTTPException and m.error.status_code==400 and m.error.detail==REASON
    else:
        cls=sqlite3.OperationalError if scenario in ['lookup_sql','reject_sql','reject_commit'] else RuntimeError
        reason='synthetic reject SQL fault' if cls is sqlite3.OperationalError else 'synthetic admin fault' if scenario in ['log_admin_action','token'] else 'synthetic topup fault' if scenario=='get_topup' else 'synthetic reject fault'
        assert type(m.error) is cls and str(m.error)==reason
    expected=None if scenario in ['missing','disappeared'] else {**row,'status':'processing'} if scenario=='lost_claim' else {**row,'status':'rejected','updated_at':m.sql_events[1][2][0]} if scenario in ['log_admin_action','token'] else row
    assert selected(m)==expected and m.db.get_wallet_credit(BUYER)==777
    seq=['get_topup']
    if scenario not in ['approved','rejected','processing','missing','get_topup','lookup_sql']:seq+=['reject_topup']
    if scenario in ['log_admin_action','token']:seq+=['log_admin_action']
    if scenario=='token':seq+=['token']
    assert m.events==seq and not m.admin_messages and logs(m)==([expected_log(m)] if scenario=='token' else [])
    sql=[] if scenario=='get_topup' else ['lookup_sql']
    if scenario in ['reject_sql','reject_commit','lost_claim','disappeared','log_admin_action','token']:sql+=['reject_sql']
    if scenario in ['reject_commit','lost_claim','disappeared','log_admin_action','token']:sql+=['reject_commit']
    assert [x[0] for x in m.sql_events]==sql
    assert_isolated(m,before)
    if scenario in ['get_topup','lookup_sql','reject_topup','reject_sql','reject_commit']:
        m.fault=None;m.events.clear();assert invoke(m)=={'ok':True} and m.error is None
        assert selected(m)['status']=='rejected' and m.db.get_wallet_credit(BUYER)==777
        assert logs(m)==[expected_log(m)] and m.admin_messages==[('synthetic-admin-token',BUYER,NOTICE)]
    repeat(m)
