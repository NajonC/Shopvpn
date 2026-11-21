"""Read-only reproduction of the exact committed encoder expression and decoder body.
This diagnostic is not reference/mutation or packet acceptance evidence.
"""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[5]
source=(ROOT/'admin_panel/server.py').read_text()
tree=ast.parse(source)
fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_decode_reseller_supply_items')
provision=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='_provision_reseller_tier')
encoder=next(n.value for n in ast.walk(provision) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='request_text' for t in n.targets) and isinstance(n.value,ast.JoinedStr))
items=[{'product_id':2,'quantity':2},{'product_id':1,'quantity':4}]
text=eval(compile(ast.Expression(encoder),'<actual encoder expression>','eval'),{'request_text':'Synthetic stored request','fixed_items':items,'_json':json})
body=ast.get_source_segment(source,fn)
namespace={};exec(compile(body,'<actual decoder body>','exec'),namespace)
decoded=namespace['_decode_reseller_supply_items'](text)
start=text.index('[[RESSELLER_SUPPLY_ITEMS:')+len('[[RESSELLER_SUPPLY_ITEMS:')
end=text.index(']]',start)
raw=text[start:end]
try:json.loads(raw)
except json.JSONDecodeError as exc:parse_error=str(exc)
else:raise AssertionError('Expected committed decoder truncation')
assert decoded==[]
print(json.dumps({'source_revision':'707f4e9956d9c0ca6f348cb9bd872d0302cf4198','source_file':'admin_panel/server.py','source_sha256':hashlib.sha256(source.encode()).hexdigest(),'decoder_line':fn.lineno,'decoder_sha256':hashlib.sha256(body.encode()).hexdigest(),'encoder_line':encoder.lineno,'encoder_expression':ast.get_source_segment(source,encoder),'input_items':items,'encoded_text':text,'raw_decoder_slice':raw,'parse_error':parse_error,'actual_decoded_items':decoded,'impact':'actual web finalizer falls back to primary selector; valid legacy encoded list loses second allocation; composite second is not selected by existing decoder'},indent=2))
