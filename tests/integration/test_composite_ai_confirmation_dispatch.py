"""T050kp: AI actions publish confirmations only; final callbacks reused."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_service_reads import services, BUYER
from tests.integration.test_composite_ai_purchase_dispatch import dispatch, cards
from tests.integration.test_composite_ai_mutation_dispatch import assert_generic_only
from tests.integration.test_composite_ai_catalog_legacy import dump

PAIRS=[('regenerate_service_access','custom'),('transfer_service','custom')]+[('delete_service',s) for s in ['custom','config','order']]

def invoke(c,mp,action,source):
 return asyncio.run(dispatch(c,mp,dict(type=action,service_id=('x'+str(c.custom) if source=='custom' else 'c'+str(c.cid)),target_telegram_id=5202),user=BUYER))

@pytest.mark.parametrize('action,source',PAIRS)
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
def test_ai_confirmation_dispatch(services,monkeypatch,action,source,kind,representation):
 c=services;c.db.add_or_update_user(5202,'target','Target');c.inject(source,kind,representation);before=dump(c.db)
 if kind=='composite':
  with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,monkeypatch,action,source)
  assert_generic_only(c)
 else:
  invoke(c,monkeypatch,action,source)
  sid='x'+str(c.custom) if source=='custom' else 'c'+str(c.cid)
  prefix={'regenerate_service_access':'svc_cutok:','transfer_service':'svc_transok:','delete_service':'mo_delok:'}[action]
  expected=prefix+sid+(':5202' if action=='transfer_service' else '')
  assert expected in cards(c)
  assert any('غیرقابل‌بازگشت' in (e.text or '') for e in c.log.events)
 assert c.calls==[], 'confirmation must not perform remote mutation/read/disclosure'
 assert [v for v in dump(c.db) if 'ai_' not in v]==[v for v in before if 'ai_' not in v]

@pytest.mark.parametrize('action,source',PAIRS)
def test_ai_confirmation_unrelated_composite(services,monkeypatch,action,source):
 c=services;c.db.add_or_update_user(5202,'target','Target');c.inject('unrelated','composite','sqlite');invoke(c,monkeypatch,action,source)
 assert any(x.startswith(('svc_cutok:','svc_transok:','mo_delok:')) for x in cards(c))
