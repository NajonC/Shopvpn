"""C19: signed MiniApp bank DELETE admission before actual destructive SQL."""
import pytest
import sqlite3
import json
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import mini,_call,MAIN_TOKEN
def dump(db):
 with db._get_conn() as conn:
  tables=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
  return {t:[tuple(r) for r in conn.execute('SELECT * FROM "'+t+'" ORDER BY rowid')] for t in tables}
import database
USER=5001

@pytest.mark.parametrize('marker',['order','product','config','legacy',None,'unrelated'])
def test_bank_delete(mini,monkeypatch,marker,access="owned"):
 c=mini;db=c.main;trace=[];auth=[]
 db.add_or_update_user(USER,'u5001','U');db.add_or_update_user(5002,'other','Other')
 cat=db.add_category('Bank');pid=db.add_product(cat,'Selected bank',12000);decoy=db.add_product(cat,'Other bank',7000)
 def assigned(p,uid,link):
  db.add_configs(p,[link]);cfg=db.take_unused_configs(p,uid,1)[0]['id'];oid=db.create_order(uid,p,12000);assert db.approve_order(oid,[cfg]);return cfg,oid
 cfg,oid=assigned(pid,USER,'vless://synthetic@selected.invalid')
 sibling,sibling_order=assigned(pid,USER,'vless://synthetic@sibling.invalid')
 foreign,foreign_order=assigned(decoy,5002,'vless://synthetic@foreign.invalid')
 original_order=db.get_order;original_product=db.get_product;original_config=db.get_config_by_id
 c.native_representation_errors=[]
 def convert(row,kind,representation):
  if row is None:return None
  if marker == 'native':
   if not isinstance(row, sqlite3.Row):c.native_representation_errors.append(representation)
   assert 'service_kind' not in row.keys(), 'native bank row unmarked'
   return row
  r=dict(row);r.pop('service_kind',None)
  if kind:r['service_kind']=kind
  return r
 monkeypatch.setattr(db,'get_order',lambda i:convert(original_order(i),'composite' if marker=='order' and i==oid else 'legacy' if marker=='legacy' else None, 'order'))
 monkeypatch.setattr(db,'get_product',lambda i:convert(original_product(i),'composite' if (marker=='product' and i==pid) or (marker=='unrelated' and i==decoy) else 'legacy' if marker=='legacy' else None, 'product'))
 monkeypatch.setattr(db,'get_config_by_id',lambda i:convert(original_config(i),'composite' if marker=='config' and i==cfg else None, 'config'))
 real_delete=db.delete_owned_config
 def delete(*a,**kw):trace.append((a,kw));return real_delete(*a,**kw)
 monkeypatch.setattr(db,'delete_owned_config',delete)
 real_auth=database.Database.add_or_update_user
 def authenticate(self,*a,**kw):
  out=real_auth(self,*a,**kw);auth.append((a,kw,dump(self),self.db_path));return out
 monkeypatch.setattr(database.Database,'add_or_update_user',authenticate)
 before=dump(db)
 try:
  code,result=_call(c.server,'DELETE',f'/api/orders/configs/{cfg}',token=MAIN_TOKEN,tg_id=5002 if access=='foreign' else USER,**({'init_data':'synthetic-invalid-signature'} if access=='invalid' else {}))
 except json.JSONDecodeError:
  assert False, "unexpected HTTP500 non-JSON bank response"
 assert not c.native_representation_errors, 'native bank representation at reference boundary'
 assert code!=500,'unexpected HTTP500'
 if access=='invalid':
  assert code==401 and result=={'detail':'initData نامعتبر است.'}, 'invalid signature cannot disclose bank composite status'
  assert auth==[] and trace==[] and dump(db)==before, 'invalid signature bank SQL untouched'
  return
 if access=='foreign':
  assert code==404 and result=={'detail':'کانفیگ یافت نشد یا متعلق به شما نیست.'}, 'foreign bank selection cannot disclose composite status'
  assert len(auth)==1 and auth[0][0][0]==5002 and dump(db)==auth[0][2], 'foreign signed bank SQL retained after own authentication'
  return
 if marker in ('order','product','config'):
  assert auth==[], 'composite bank deletion authenticated before refusal'
  assert trace==[], 'composite bank deletion reached delete_owned_config'
  assert dump(db)==before, 'composite bank deletion pre-request SQL including sqlite_sequence unchanged'
  assert code==403 and result=={'detail':'composite_unsupported'},'explicit bank deletion composite reason'
 else:
  assert len(auth)==1 and auth[0][0]==(USER,'u5001','U') and auth[0][1]=={} and auth[0][3]==db.db_path, 'exact single signed bank authentication args and database'
  assert trace==[((cfg,USER),{})], 'exact bank deletion selected config and owner'
  assert code==200 and result=={'status':'ok'}, 'permitted bank deletion success'
  expected={t:list(rows) for t,rows in auth[0][2].items()}
  with db._get_conn() as conn:
   assert conn.execute('SELECT * FROM configs WHERE id=?',(cfg,)).fetchone() is None,'selected bank config removed'
   assert conn.execute('SELECT user_deleted FROM orders WHERE id=?',(oid,)).fetchone()[0]==1,'empty associated order hidden'
  assert [r['id'] for r in db.get_user_orders(USER)]==[sibling_order],'visible sibling retained only'
  after=dump(db)
  # Reconstruct exactly the two allowed SQL changes; every other row remains byte-equivalent.
  columns={}
  with db._get_conn() as conn:
   for t in ['configs','orders']:columns[t]=[r[1] for r in conn.execute('PRAGMA table_info('+t+')')]
  expected['configs']=[r for r in expected['configs'] if r[columns['configs'].index('id')]!=cfg]
  rows=[]
  for row in expected['orders']:
   r=list(row)
   if r[columns['orders'].index('id')]==oid:r[columns['orders'].index('user_deleted')]=1
   rows.append(tuple(r))
  expected['orders']=rows
  assert after==expected,'only selected config deletion and associated order hiding; siblings other owner retained'


def test_native_bank_delete(mini, monkeypatch):
 test_bank_delete(mini, monkeypatch, 'native')


def test_bank_invalid_signature(mini,monkeypatch):
 test_bank_delete(mini,monkeypatch,"config",access="invalid")

def test_bank_foreign_selection(mini,monkeypatch):
 test_bank_delete(mini,monkeypatch,"config",access="foreign")
