set -eu
date -u
python3 - <<'PY'
import urllib.request,json,time,subprocess,pathlib
root=pathlib.Path('/home/wangxiaoyu/rua/current_vision_sim_20261209_v1')
try:
 request=urllib.request.Request('http://127.0.0.1:18927/call',
     json.dumps({'method':'shutdown','args':[],'kwargs':{},'session_id':None}).encode(),
     {'Content-Type':'application/json'})
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 print(opener.open(request,timeout=5).read().decode())
except Exception as exc:print(type(exc).__name__,str(exc))
time.sleep(2)
subprocess.run(['tmux','has-session','-t','rua-current-vision-vla'])
rows=subprocess.check_output(['ps','-eo','pid,args'],text=True)
print('OWN_PROCESSES',[r for r in rows.splitlines() if str(root/'serve.py') in r])
PY
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv
nvidia-smi --query-gpu=index,uuid,memory.used --format=csv
