"""Actual notification payload/transport/outcome and scheduled-task lifecycle mutations."""
from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parent.parent/'T050in-io/variants.py'
spec=importlib.util.spec_from_file_location('prior_variants',p);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
once=prior.once;change=prior.change
SOURCES=['admin_panel/server.py','admin_panel/telegram_notify.py']
def variants(web,transport):
    yield 'reference',web,transport
    for name,b,a in [
      ('skip_token_guard','if not bot_token:','if False:'),
      ('overstrict_token','if not bot_token:','if True:'),
      ('wrong_url','/sendMessage','/wrong'),
      ('wrong_chat','"chat_id": chat_id','"chat_id": 9999'),
      ('wrong_text','"text": text','"text": "wrong"'),
      ('skip_parse','if parse_mode:','if False:'),
      ('skip_markup','if reply_markup:','if False:'),
      ('ascii_markup','ensure_ascii=False','ensure_ascii=True'),
      ('timeout','total=10','total=20'),
      ('status_overbroad','resp.status == 200','resp.status < 300'),
      ('status_always_true','resp.status == 200','True'),
      ('status_always_false','resp.status == 200','False'),
      ('read_json','return resp.status == 200','await resp.json()\n                return resp.status == 200'),
      ('exception_true','        return False\n','        return True\n'),
      ('cancel_swallowed','except Exception:','except BaseException:'),
      ('skip_log','        logger.exception("ارسال پیام تلگرام به %s ناموفق بود", chat_id)','        pass'),
    ]:
        if name=='exception_true':
            def fn(s):
                pos=s.index('    except Exception:');return s[:pos]+once(s[pos:],b,a)
        else:fn=lambda s,b=b,a=a:once(s,b,a)
        yield name,web,change(transport,'send_message',fn)
    line='asyncio.create_task(tg_send(_bot_token(), chat_id, text))'
    for name,a in [
      ('await_instead_of_schedule','await tg_send(_bot_token(), chat_id, text)'),
      ('skip_schedule','pass'),
      ('duplicate_schedule',line+'\n    '+line),
      ('schedule_wrong_token','asyncio.create_task(tg_send("wrong", chat_id, text))'),
      ('schedule_wrong_chat','asyncio.create_task(tg_send(_bot_token(), 9999, text))'),
      ('schedule_wrong_text','asyncio.create_task(tg_send(_bot_token(), chat_id, "wrong"))'),
    ]:yield name,change(web,'notify_user',lambda s:once(s,line,a)),transport
