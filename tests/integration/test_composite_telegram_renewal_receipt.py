"""T050kk: contextless renewal receipt isolation, actual renewal notifier branch.
Positive owned checkout/payment-attempt association is T211–T214, not this fixture.
"""
import asyncio
import pytest
from tests.integration.test_composite_telegram_renewal_checkout import checkout,prepare,BUYER
from tests.integration.test_composite_telegram_renewal_cards import payment,state
from tests.integration.test_composite_telegram_service_reads import services
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests._harness.legacy_bot import FakeMessage,FakeUser,FakeFile,RecordingBot,TelegramLog,find_handler,callback_rows
import handlers_user

def setup(c,marker='custom',kind=None,representation='dict',mode='full'):
 prepare(c,marker if marker!='renewal' else 'custom',kind if marker!='renewal' else None,representation);payment(c,mode,'config' if marker in ('config','order') else 'custom')
 if marker=='renewal':c.renewal_kind=kind

def invoke(c,media='photo',blocked=False):
 async def run():
  log=TelegramLog();c.events=log.events;bot=RecordingBot(log,blocked_chat_ids=[9001] if blocked else []);c.files=[]
  for name in ['send_photo','send_document']:
   real=getattr(bot,name)
   async def capture(chat_id,file_id,_real=real,_name=name,**kw):
    row=c.db.get_order(c.payment_order);c.files.append((_name,chat_id,file_id,row['receipt_file_id'],row['receipt_type']))
    return await _real(chat_id,file_id,**kw)
   setattr(bot,name,capture)
  msg=FakeMessage(log,BUYER,from_user=FakeUser(BUYER),photo=[FakeFile('small'),FakeFile('synthetic-photo')] if media in ('photo','both') else None,document=FakeFile('synthetic-document') if media in ('document','both') else None)
  await find_handler(c.router,'message','receive_renewal_receipt')(msg,c.state,bot)
  return log.events
 return asyncio.run(run())

@pytest.mark.parametrize('marker',['renewal','custom','config','order'])
@pytest.mark.parametrize('representation',['dict','sqlite'])
@pytest.mark.parametrize('media',['photo','document'])
def test_contextless_composite_receipt_before_effects(checkout,marker,representation,media):
 c=checkout;setup(c,marker,'composite',representation);before=dump(c.db);st=state(c)
 with pytest.raises(ValueError,match='^composite_unsupported$'):invoke(c,media)
 assert c.files==[] and c.events==[] and c.effects==[] and c.calls==[]
 assert dump(c.db)==before and state(c)==st

@pytest.mark.parametrize('kind',[None,'legacy'])
@pytest.mark.parametrize('target',['custom','config'])
@pytest.mark.parametrize('media',['photo','document','both'])
def test_legacy_renewal_receipt_exact(checkout,kind,target,media):
 c=checkout;setup(c,target,kind,'sqlite');c.renewal_kind=kind;before=dict(c.db.get_order(c.payment_order));events=invoke(c,media)
 typ='photo' if media in ('photo','both') else 'document';file='synthetic-'+typ;row=dict(c.db.get_order(c.payment_order));target_id=c.custom if target=='custom' else c.cid
 assert c.files==[('send_'+typ,9001,file,file,typ)]
 assert [e.kind for e in events]==['send_'+typ,'message_answer']
 target_label='کانفیگ شخصی' if target=='custom' else 'کانفیگ بانک (استخر)'
 assert events[0].text==f'🧾 سفارش تمدید سرویس #{c.payment_order}\n👤 کاربر: Buyer (@buyer)\n🆔 آیدی عددی: {BUYER}\n🔄 نوع: تمدید کامل سرویس\n🎯 هدف: {target_label} #{target_id}\n🔋 افزایش حجم: 17 گیگابایت\n⏱ افزایش زمان: 30 روز\n💰 قیمت پایه: 3,000 تومان\n👛 استفاده از کیف پول: 1,000 تومان\n💵 مبلغ قابل پرداخت: 2,000 تومان'
 assert callback_rows(events[0].reply_markup)==[[f'order_approve:{c.payment_order}',f'order_reject:{c.payment_order}']]
 assert (row['receipt_file_id'],row['receipt_type'],row['status'],row['admin_chat_id'],row['admin_message_id'])==(file,typ,'pending',9001,events[0].message_id)
 assert {k for k in row if row[k]!=before[k]}<={'receipt_file_id','receipt_type','admin_chat_id','admin_message_id'}
 assert state(c)==(None,{}) and events[1].reply_markup is not None
 assert events[1].text=='✅ رسید شما برای بررسی ارسال شد. پس از تایید ادمین، سرویس شما تمدید خواهد شد.'

@pytest.mark.parametrize('reason',['missing','approved','no_file'])
def test_renewal_receipt_invalid_or_prompt(checkout,reason):
 c=checkout;setup(c)
 if reason=='missing':asyncio.run(c.state.set_data({'order_id':99999}))
 elif reason=='approved':c.db.approve_renewal_order(c.payment_order)
 c.effects.clear();before=dump(c.db);st=state(c);events=invoke(c,'none' if reason=='no_file' else 'photo')
 assert c.files==[] and dump(c.db)==before and len(events)==1
 assert events[0].text==('لطفاً عکس یا فایل رسید پرداخت را ارسال کنید.' if reason=='no_file' else 'سفارش معتبر یافت نشد. لطفاً دوباره از منو شروع کنید.')
 assert state(c)==(st if reason=='no_file' else (None,{}))

def test_unrelated_composite_renewal_receipt_allowed(checkout):
 c=checkout;setup(c,'unrelated','composite');assert invoke(c)

def test_blocked_admin_renewal_receipt_retains_persistence(checkout):
 c=checkout;setup(c);events=invoke(c,'document',True);row=c.db.get_order(c.payment_order)
 assert row['receipt_file_id']=='synthetic-document' and row['receipt_type']=='document' and row['admin_chat_id'] is None
 assert len(c.files)==1 and not events[0].delivered and events[1].text.startswith('✅') and state(c)==(None,{})


def test_legacy_renewal_inline_menu(checkout):
 import keyboards
 c=checkout;setup(c);c.db.set_setting('main_menu_inline_enabled','1');events=invoke(c)
 assert [e.kind for e in events]==['send_photo','message_answer','message_answer']
 assert events[1].reply_markup==keyboards.menu_for_user(c.db,BUYER,True)
 assert events[2].text=='📋 منو:' and events[2].reply_markup==keyboards.inline_menu_for_user(c.db,BUYER,True)
 assert state(c)==(None,{})
