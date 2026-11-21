"""T050ko: independent QR and individual-link dispatch before disclosure."""
import asyncio
import pytest
from tests.integration.test_composite_telegram_service_reads import services,BUYER
from tests.integration.test_composite_ai_purchase_dispatch import dispatch
from tests.integration.test_composite_ai_mutation_dispatch import assert_generic_only
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import RecordingBot

@pytest.fixture
def disclosure(services,monkeypatch):
 c=services;c.photos=[];original=RecordingBot.send_photo
 async def photo(bot,chat,buffer,caption=None,**kwargs):
  c.photos.append((chat,buffer.filename,buffer.data,caption));return await original(bot,chat,buffer,caption=caption,**kwargs)
 monkeypatch.setattr(RecordingBot,'send_photo',photo)
 return c

def invoke(c,mp,action,source='custom'):
 return asyncio.run(dispatch(c,mp,dict(type=action,service_id='x'+str(c.custom) if source=='custom' else 'c'+str(c.cid)),user=BUYER))

@pytest.mark.parametrize('action',['send_service_qr','send_individual_configs'])
@pytest.mark.parametrize('source',['custom','config','order'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('kind',[None,'legacy','composite'])
def test_ai_disclosure_dispatch(disclosure,monkeypatch,action,source,representation,kind):
 c=disclosure;c.inject(source,kind,representation);before=dump(c.db)
 if kind=='composite':
  with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,monkeypatch,action,source)
  assert c.calls==[] and c.photos==[];assert_generic_only(c)
 else:
  invoke(c,monkeypatch,action,source);url='https://sub.example.invalid/'+('custom' if source=='custom' else 'stock')
  if action=='send_service_qr':
   assert c.calls==[('qr',url)] and c.photos==[(BUYER,'config_qr.png',b'synthetic-qr','⬜ کیوآر کانفیگ شما')]
   assert [(e.chat_id,e.text) for e in c.log.events if e.kind=='send_photo']==[(BUYER,'⬜ کیوآر کانفیگ شما')]
  else:
   assert c.calls==[('links',url)] and c.photos==[]
   messages=[e for e in c.log.events if e.kind=='message_answer'];assert messages[-1].text=='📋 کانفیگ‌های تکی این سرویس (1 عدد):\n\n`vless://synthetic-link`' and messages[-1].parse_mode=='Markdown'
 assert [v for v in dump(c.db) if 'ai_' not in v]==[v for v in before if 'ai_' not in v]

@pytest.mark.parametrize('action',['send_service_qr','send_individual_configs'])
def test_ai_disclosure_unrelated_composite(disclosure,monkeypatch,action):
 c=disclosure;c.inject('unrelated','composite','sqlite');invoke(c,monkeypatch,action);assert len(c.calls)==1
