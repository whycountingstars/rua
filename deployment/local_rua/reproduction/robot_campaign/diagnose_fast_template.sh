HF_HUB_OFFLINE=1 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import base64,copy,hashlib,io,json,pathlib,traceback
from PIL import Image
from transformers import AutoProcessor
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
request=json.loads((r/'fast_service_v2/request_0001.request.json').read_bytes())
print('REQUEST_KEYS',list(request))
print('TOOLS_TYPE',type(request.get('tools')).__name__)
print('TOOLS',json.dumps(request.get('tools'))[:2200])
messages=request['messages']
print('MESSAGE_SHAPES',[(m.get('role'),type(m.get('content')).__name__,[type(c).__name__ for c in m.get('content',[])][:8] if isinstance(m.get('content'),list) else None) for m in messages])
for m in messages:
 if isinstance(m.get('content'),list):
  for c in m['content']:
   if c.get('type')=='image_url':
    im=Image.open(io.BytesIO(base64.b64decode(c['image_url']['url'].split(',',1)[1]))).convert('RGB')
    c.clear();c.update(type='image',image=im)
p=AutoProcessor.from_pretrained(r/'Fast-RUA-4B-SFT',local_files_only=True)
for m in messages:
 if isinstance(m.get('content'),str):m['content']=[{'type':'text','text':m['content']}]
for label,items in [('initial',messages),('tool_roundtrip',messages+[
 {'role':'assistant','content':[],'tool_calls':[{'id':'cpu_only','type':'function','function':{'name':'python','arguments':{'code':"print('diagnostic')"}}}]},
 {'role':'tool','tool_call_id':'cpu_only','content':[{'type':'text','text':'diagnostic'}]}])]:
 try:
  x=p.apply_chat_template(items,tools=request.get('tools',[]),enable_thinking=False,add_generation_prompt=True,tokenize=True,return_dict=True,return_tensors='pt')
  print('TEMPLATE_OK',label,list(x),x['input_ids'].shape[-1],hashlib.sha256(x['input_ids'].numpy().tobytes()).hexdigest())
 except Exception:
  traceback.print_exc()
PY
