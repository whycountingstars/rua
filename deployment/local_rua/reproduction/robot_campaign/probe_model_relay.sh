set -euo pipefail
python3 - <<'PY'
import hashlib,json,pathlib,time,urllib.request,urllib.error
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
url='http://127.0.0.1:19312'
with urllib.request.urlopen(url+'/health',timeout=15) as f: print('relay_health',f.read().decode())
body=json.dumps({'model':'gpt-4o','messages':[{'role':'user','content':'Reply with OK only.'}],'max_tokens':10,'temperature':0}).encode()
(r/'gpt4o_probe.request.json').write_bytes(body)
request=urllib.request.Request(url+'/v1/chat/completions',body,headers={'Content-Type':'application/json'})
t=time.monotonic()
try:
 with urllib.request.urlopen(request,timeout=70) as f: response,status=f.read(),f.status
except urllib.error.HTTPError as e:response,status=e.read(),e.code
(r/'gpt4o_probe.response.json').write_bytes(response)
value=json.loads(response)
receipt={'status':status,'usage':value.get('usage'),'response_sha256':hashlib.sha256(response).hexdigest(),'elapsed_seconds':time.monotonic()-t,'requested_model':'gpt-4o','reported_model':value.get('model')}
(r/'gpt4o_probe.receipt.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
PY
