set -eu
date -u
nvidia-smi --query-gpu=index,uuid,pci.bus_id,memory.used,memory.total --format=csv
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv
tmux list-sessions || true
python3 - <<'PY'
import pathlib,socket,json
root=pathlib.Path('/home/wangxiaoyu/rua')
for port in [18105,18927]:
 s=socket.socket();s.settimeout(.5);print('PORT',port,s.connect_ex(('127.0.0.1',port)));s.close()
for relative in ['serve_remote.py','worker_b/b7_serve.py','logs/download_complete.json']:
 p=root/relative;print('FILE',relative,p.exists())
 if p.exists():
  if relative.endswith('.py'):print(p.read_text()[:17000])
  else:
   data=json.loads(p.read_text());print(json.dumps({k:data.get(k) for k in ['repo','revision','files']}))
print('B7_FILES',[str(p) for p in (root/'worker_b').glob('*b7*')])
PY
