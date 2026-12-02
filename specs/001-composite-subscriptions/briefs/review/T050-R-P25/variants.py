"""R40 test-only engine reference; deterministic independent behavioral edits."""
import ast
SOURCES=['renewal_engine.py']
EXPECT={}
ORDER='''    def composite(row):
        return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
    if composite(order):
        raise RenewalError("Unsupported composite direct renewal")
    if order["renewal_target_kind"] == "config":
        pool = db.get_config_by_id(order["renewal_target_id"])
        pool = pool if pool is not None and pool["assigned_user_id"] == order["user_id"] else None
        product = db.get_product(pool["product_id"]) if pool is not None else None
        if composite(pool) or composite(product):
            raise RenewalError("Unsupported composite direct pool renewal")
'''
CUSTOM='''        selected_product = db.get_custom_config_product(cc["product_id"]) if cc["product_id"] is not None else None
        if composite(cc) or composite(selected_product):
            raise RenewalError("Unsupported composite direct custom renewal")
'''
def replace(s,a,b):
    assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b);ast.parse(s);return s

def variants(s):
    ref=replace(s,'    kind = order["renewal_target_kind"]',ORDER+'    kind = order["renewal_target_kind"]')
    ref=replace(ref,'        server = db.get_panel_server(cc["panel_server_id"])',CUSTOM+'        server = db.get_panel_server(cc["panel_server_id"])')
    yield 'reference',ref
    edits=[
      ('omit_target','composite(cc) or composite(selected_product)','composite(selected_product)','target','direct selected renewal crossed'),
      ('omit_product','composite(cc) or composite(selected_product)','composite(cc)','product','direct selected renewal crossed'),
      ('late','        selected_product =','        get_provider(db.get_panel_server(cc["panel_server_id"]))\n        selected_product =','target','direct selected renewal crossed'),
      ('reason','Unsupported composite direct custom renewal','Unavailable','product','explicit direct selected renewal refusal'),
      ('wrong_namespace','db.get_custom_config_product(cc["product_id"])','db.get_product(cc["product_id"])','product','direct selected renewal crossed'),
      ('wrong_product','db.get_custom_config_product(cc["product_id"])','db.get_custom_config_product(cc["product_id"]+1)','product','direct selected renewal crossed'),
      ('strict_legacy','composite(cc) or composite(selected_product)','True','legacy','Unsupported composite'),
      ('strict_null','composite(cc) or composite(selected_product)','cc["product_id"] is None or composite(cc) or composite(selected_product)','null_product','Unsupported composite'),
      ('strict_absent','composite(cc) or composite(selected_product)','"service_kind" not in cc.keys() or composite(cc) or composite(selected_product)','absent','Unsupported composite'),
      ('wrong_name','cc["username"], add_volume_gb','"wrong", add_volume_gb','absent','exact direct remote/readback/apply sequence'),
      ('wrong_volume','add_volume_gb=add_volume','add_volume_gb=1','absent','exact direct remote/readback/apply sequence'),
      ('wrong_days','add_days=add_days','add_days=1','absent','exact direct remote/readback/apply sequence'),
      ('no_reset','reset_usage=(mode == "full")','reset_usage=False','absent','exact direct remote/readback/apply sequence'),
      ('no_preserve','preserve_remaining=(mode == "full")','preserve_remaining=False','absent','exact direct remote/readback/apply sequence'),
      ('cap','set_volume_gb=set_volume_gb','set_volume_gb=20','absent','exact direct apply arguments'),
      ('local_id','            cc["id"], add_volume, add_days','            cc["id"]+1, add_volume, add_days','absent','exact direct apply arguments'),
      ('local_reset','full_reset=(mode == "full")','full_reset=False','absent','exact direct apply arguments'),
      ('early_persist','        try:\n            provider =','        db.apply_custom_config_renewal(cc["id"], add_volume, add_days, full_reset=True, set_volume_gb=26)\n        try:\n            provider =','absent','direct remote before local ordering'),
    ]
    for name,a,b,mode,reason in edits:
        EXPECT[name]=[(mode,reason)];yield name,replace(ref,a,b)
