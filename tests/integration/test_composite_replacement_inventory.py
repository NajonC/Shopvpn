"""R09: fixed replacement includes omitted owned inventory before profile effects."""
import pytest
from tests.integration.test_composite_admin_initial_supply import initial_supply,http
from tests.integration.test_composite_no_bot_fulfillment import fulfillment,OWNER,ADMIN
from tests.integration.test_composite_ai_catalog_legacy import dump
REASON='تنظیم چندمحصولی نمایندگی از پنل مدیریت'

@pytest.mark.parametrize('marker',[None,'legacy','composite','other_owner'])
def test_omitted_owned_inventory(initial_supply,monkeypatch,marker):
 c=initial_supply;db=c.db
 db.set_reseller_status(OWNER,True);db.set_reseller_supply_model(OWNER,'volume_credit',None)
 db.grant_reseller_product_credit(OWNER,c.p,5);db.grant_reseller_product_credit(OWNER,c.sibling,9)
 db.grant_reseller_product_credit(6102,c.p,11);db.grant_reseller_product_credit(6102,c.decoy,5)
 # Equal visible names never identify an inventory record or its owner.
 with db._get_conn() as conn:
  conn.execute('UPDATE products SET name=?',('Same visible name',));conn.execute('DELETE FROM reseller_credit_log')
 original=db.get_product
 def selected(pid):
  row=original(pid)
  if row is None:return None
  value=dict(row);value.pop('service_kind',None)
  if pid==c.p and marker in ('legacy','composite'):value['service_kind']=marker
  if pid==c.decoy and marker=='other_owner':value['service_kind']='composite'
  return value
 monkeypatch.setattr(db,'get_product',selected)
 c.events.clear();c.effects.clear();before=dump(db);fsm=c.fsm()
 body={'owner_name':'Changed owner','enabled':False,'supply_model':'fixed_product','panel_server_id':c.panel,'supply_products':[{'product_id':c.sibling,'qty':9}]}
 response=http(c,'PATCH',f'/api/resellers/{OWNER}',body)
 assert response.status_code!=500, 'unexpected replacement HTTP500'
 if marker=='composite':
  assert c.events==[] and c.effects==[], 'omitted composite replacement reached profile/status/model write'
  assert dump(db)==before, 'omitted composite replacement changed SQL including sequence/log/audit'
  assert c.fsm()==fsm and c.messages==[], 'omitted composite replacement published state'
  assert response.status_code==403 and response.json()=={'detail':'composite_unsupported'}, 'explicit omitted composite replacement refusal'
  return
 assert response.status_code==200 and response.json()=={'ok':True}, 'ordinary omitted replacement permitted'
 adjustments=[e for e in c.events if e[0]=='adjust_reseller_product_credit']
 expected={(OWNER,c.p,-5,ADMIN,REASON)}
 actual={(e[1][0],e[1][1],e[1][2],e[2].get('admin_id'),e[2].get('reason')) for e in adjustments}
 assert len(adjustments)==1 and actual==expected, 'exact omitted replacement owner/product/negative delta/admin/reason set'
 credit=sorted([(OWNER,c.p,0),(OWNER,c.sibling,9),(6102,c.p,11),(6102,c.decoy,5)])
 log=[(OWNER,0,REASON,ADMIN)]
 audit_args=(ADMIN,'reseller_level2_edit',f'ویرایش نماینده {OWNER} (پنل وب - owner)','reseller',OWNER)
 audits=[e for e in c.events if e[0]=='log_admin_action']
 assert len(audits)==1 and audits[0][1:3]==(audit_args,{}), 'exact replacement final audit actor and owner'
 assert audits[0][3]['credit']==credit and audits[0][3]['logs']==log, 'replacement audit after last negative adjustment and log'
 assert [e[0] for e in c.events]==['update_user_profile','set_reseller_status','set_reseller_supply_model','adjust_reseller_product_credit','set_reseller_panel','log_admin_action'], 'replacement profile/status/model/adjust/panel/audit order'
 assert c.events[0][1:3]==((OWNER,),{'first_name':'Changed owner'}), 'replacement profile selected owner'
 assert c.events[1][1:3]==((OWNER,False),{}), 'replacement selected status'
 assert c.events[2][1:3]==((OWNER,'fixed_product',c.sibling),{}), 'replacement selected model and submitted product'
 assert c.events[-2][1:3]==((OWNER,c.panel),{}), 'replacement selected panel'
 state=c.snapshot()
 assert state['credit']==credit and state['logs']==log, 'exact replacement SQL; unchanged sibling and other owner'
 assert state['audits']==[(ADMIN,'reseller_level2_edit',audit_args[2],'reseller',str(OWNER))], 'exact replacement persisted audit'
 assert db.get_user(OWNER)['first_name']=='Changed owner' and not db.is_reseller(OWNER), 'replacement profile and status persisted'
 assert db.get_reseller_supply(OWNER)['product_id']==c.sibling, 'replacement supply persisted'
 assert c.fsm()==fsm and c.messages==[], 'replacement no unrelated publication'
