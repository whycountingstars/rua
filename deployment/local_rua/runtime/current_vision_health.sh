set -eu
hostname
python3 - <<'PY'
import urllib.request,json,socket
body=json.dumps({'method':'healthz','args':[],'kwargs':{},'session_id':None}).encode()
op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
 request=urllib.request.Request('http://127.0.0.1:18927/call',body,{'Content-Type':'application/json'})
 print(op.open(request,timeout=5).read().decode())
except Exception as exc:print(type(exc).__name__,str(exc))
PY
tail -c 1500 /home/wangxiaoyu/rua/current_vision_sim_20261209_v1/service.log
