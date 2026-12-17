python3 - <<'PY'
import pathlib,json,subprocess,hashlib
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
run=root/'overnight_20261212'
out={}
for name in ['selective_confirmation_v1','projection_v1','logiv_retry_v2','fast_original_sim_probe_v3','replay_v1']:
 p=run/name
 item={}
 for filename in ['finished.json','development_gate.json','review.json','commands.json']:
  f=p/filename
  if f.is_file():item[filename]=json.loads(f.read_bytes())
 for f in [run/(name+'.log'),run/(name+'.exit')]:
  if f.is_file():item[f.name]=f.read_text(errors='replace')[-7000:]
 out[name]=item
for name in ['fast_sim_overlay_build_v2.json','fast4b_uploaded_verified.json']:
 p=run/name
 if p.is_file():out[name]=json.loads(p.read_bytes())
manifest=pathlib.Path('/home/wangxiaoyu/rua/worker_b8/files.json')
out['b8_manifest_sha256']=hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.is_file() else None
for name,cmd in [('gpu',['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader']),('compute',['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader']),('tmux',['tmux','list-sessions'])]:
 r=subprocess.run(cmd,capture_output=True,text=True);out[name]={'code':r.returncode,'stdout':r.stdout}
print(json.dumps(out))
PY
