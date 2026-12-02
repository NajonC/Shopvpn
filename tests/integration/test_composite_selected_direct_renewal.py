"""R40 directly enters custom renewal; no payment finalizer can mask admission."""
import asyncio
import pytest
import renewal_engine
from tests.integration.test_composite_telegram_custom_selection_guards import catalog, USER_ID
from tests.integration.test_composite_gateway_renewal_guards import setup, LINK, RENEWED
from tests.integration.test_composite_ai_catalog_legacy import dump

MODES=('target','product','legacy','absent','null_product','unrelated','collision')
@pytest.mark.parametrize('mode',MODES)
def test_selected_direct_renewal(catalog,monkeypatch,caplog,mode):
    c=catalog;setup(c,monkeypatch,'abangateway_payment','dict')
    cp=c.db.create_custom_config_product('Selected custom product',c.s1,flat_price_per_gb=1000)
    cp2=c.db.create_custom_config_product('Sibling custom product',c.s2,flat_price_per_gb=2000)
    with c.db._get_conn() as conn:
        conn.execute('UPDATE custom_configs SET product_id=? WHERE id=?',(None if mode=='null_product' else cp,c.target))
        conn.execute('UPDATE custom_configs SET product_id=? WHERE id=?',(cp2,c.sibling))
    for name,selected in [('get_custom_config_owned',c.target),('get_custom_config_product',cp),('get_product',cp)]:
        original=getattr(c.db,name)
        def read(*a,_name=name,_selected=selected,_original=original,**kw):
            row=_original(*a,**kw)
            if row is None:return None
            row=dict(row);row.pop('service_kind',None)
            marked=(_name=='get_custom_config_owned' and mode=='target' and a[0]==c.target) or (_name=='get_custom_config_product' and ((mode=='product' and a[0]==cp) or (mode=='unrelated' and a[0]==cp2))) or (_name=='get_product' and mode=='collision' and a[0]==cp)
            if marked:row['service_kind']='composite'
            elif mode=='legacy':row['service_kind']='legacy'
            return row
        monkeypatch.setattr(c.db,name,read)
    before=dump(c.db);events=[];provider=renewal_engine.get_provider
    def factory(server):events.append(('get_provider',dict(server),dump(c.db)));return provider(server)
    monkeypatch.setattr(renewal_engine,'get_provider',factory)
    original=c.db.apply_custom_config_renewal
    def apply(*a,**kw):events.append(('apply',a,kw,dump(c.db)));return original(*a,**kw)
    monkeypatch.setattr(c.db,'apply_custom_config_renewal',apply)
    order=c.db.get_order(c.oid)
    if mode in {'target','product'}:
        error=None
        try:asyncio.run(renewal_engine.execute_renewal(c.db,order))
        except renewal_engine.RenewalError as exc:error=str(exc)
        assert not events and not c.trace and dump(c.db)==before,'direct selected renewal crossed provider/local/history boundary'
        assert error is not None and 'composite' in error.lower(),'explicit direct selected renewal refusal'
        assert LINK not in error+caplog.text and 'fake_pass_1' not in error+caplog.text
        return
    assert asyncio.run(renewal_engine.execute_renewal(c.db,order))==RENEWED,'permitted full direct renewal'
    assert [e[0] for e in events]==['get_provider','apply'],'direct remote before local ordering'
    assert events[0]==('get_provider',dict(c.db.get_panel_server(c.s1)),before),'exact direct provider selection before effects'
    assert events[1]==('apply',(c.target,20,30),{'full_reset':True,'set_volume_gb':26.0},before),'exact direct apply arguments before local effects'
    assert c.trace==[('factory',c.s1),('update','renew_name',dict(add_volume_gb=20,add_days=30,reset_usage=True,preserve_remaining=True)),('usage','renew_name'),('apply_custom_config_renewal',(c.target,20,30),dict(full_reset=True,set_volume_gb=26.0))],'exact direct remote/readback/apply sequence'
    with c.db._get_conn() as conn:
        row=dict(conn.execute('SELECT * FROM custom_configs WHERE id=?',(c.target,)).fetchone())
        sibling=dict(conn.execute('SELECT * FROM custom_configs WHERE id=?',(c.sibling,)).fetchone())
    assert (row['volume_gb'],row['duration_days'],row['expires_at'])==(26,60,'2030-01-31T00:00:00'),'direct persisted returned cap and days'
    assert (row['user_id'],row['panel_server_id'],row['username'],row['subscription_url'])==(USER_ID,c.s1,'renew_name',LINK),'direct retained identity'
    assert sibling['volume_gb']==99 and sibling['duration_days']==60 and sibling['username']=='sibling','direct sibling retained'
    assert [(r['event_type'],r['detail']) for r in c.db.get_custom_config_history(c.target)]==[('renewal','+20 گیگ / +30 روز'),('purchase','10 گیگ / 30 روز')],'direct exact renewal history'
    assert c.db.get_order(c.oid)['status']=='pending' and c.db.get_wallet_credit(USER_ID)==0,'direct engine does not settle payment'
