"""Supplemental sensitive SQL and caller ordering mutations; unchanged tests."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('main_variants',Path(__file__).with_name('main_variants.py'));main=importlib.util.module_from_spec(spec);spec.loader.exec_module(main)
SOURCES=main.SOURCES
once,change=main.once,main.change
def variants(*texts):
    first=next(main.variants(*texts));ref=dict(zip(SOURCES,first[1:]));yield first
    edits=[
      ('database.py','take_unused_configs','fifo','ORDER BY id LIMIT ?','ORDER BY id DESC LIMIT ?'),
      ('database.py','take_unused_configs','duration','timedelta(days=duration_days)','timedelta(days=1)'),
      ('database.py','approve_order','linkage','[(order_id, cid) for cid in config_ids]','[(None, cid) for cid in config_ids]'),
      (SOURCES[0],'finalize_paid_order','omit_reward','reward_info = db.reward_referrer_if_first_purchase(order["user_id"], order["base_price"])','reward_info = None'),
      (SOURCES[0],'finalize_paid_order','wrong_alert_product','check_and_notify_low_stock(bot.send_message, db, order["product_id"])','check_and_notify_low_stock(bot.send_message, db, 99999)'),
    ]
    for file,fn,name,b,a in edits:
        mut=dict(ref);mut[file]=change(ref[file],fn,lambda s:once(s,b,a));yield name,*(mut[n] for n in SOURCES)
    s=ref[SOURCES[0]];start=s.index('        await deliver_config_to_user(\n',s.index('    else:\n        product ='));end=s.index('\n\n    reward_info',start);block=s[start:end]
    for name,text in [('omit_delivery',once(s,block,'        pass')),('alert_after_delivery',once(once(s,'            await check_and_notify_low_stock(bot.send_message, db, order["product_id"])\n',''),block,block+'\n        await check_and_notify_low_stock(bot.send_message, db, order["product_id"])'))]:
        mut=dict(ref);mut[SOURCES[0]]=text;yield name,*(mut[n] for n in SOURCES)
