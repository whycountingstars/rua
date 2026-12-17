python3 - <<'PY'
import json,pathlib,subprocess,time,urllib.request
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
out={'time':time.strftime('%Y-%m-%d %H:%M:%S')}
for name in ['selective_confirmation_v1','can_projection_confirmation_v1','can_projection_replication_v2','fast_shared_v1','fast_shared_v2','fast_original_policy_v1','fast_original_policy_v2','fast_original_policy_v3','fast_shared_v3','logiv_v1','logiv_evidence_v1','capture_reuse_development_v1','anchor_sensor_probe_v1','anchor_confirmation_v1','head_capture_development_v1','fresh_control_v1','fresh_resume_v1','anchor_replay_v2']:
 p=r/name
 item={'finished':(p/'finished.json').is_file()}
 f=p/'commands.json'
 if f.is_file():
  rows=json.loads(f.read_bytes());item.update(commands=len(rows),last=[{k:x.get(k) for k in ['label','returncode','seconds']} for x in rows[-2:]])
 item['episodes']=[]
 for f in p.rglob('episodes.jsonl'):
  rows=[json.loads(x) for x in f.read_text().splitlines() if x.strip()]
  item['episodes'].append({'campaign':str(f.parent.parent.parent.relative_to(p)),'rows':len(rows),'success':sum(x.get('official_success') is True for x in rows),'infra':sum(bool(x.get('infra_failure')) for x in rows)})
 out[name]=item
for name in ['fast_libero_overlay_build_v1','fast_libero_overlay_build_v2','fast_libero_overlay_build_v3','fast_libero_overlay_build_v4','fast_libero_overlay_build_v5','fast_original_sim_probe_v4','fast_service_v1','fast_model_queue_v3','fast_original_queue_v3','fast_shared_queue_v3','fast_service_v2','fast_original_policy_v1','fast_original_queue_v2','fast_shared_queue_v2','observe_profile_v1','observe_profile_v2','logiv_evidence_v1','capture_reuse_development_v1','anchor_sensor_probe_v1','anchor_confirmation_v1','head_capture_development_v1','fresh_control_v1','fresh_resume_v1','anchor_replay_v2']:
 for suffix in ['.exit','.log']:
  p=r/(name+suffix)
  if p.is_file():out[name+suffix]=p.read_text(errors='replace')[-2200:]
for name in ['B_official_libero_assets.tar.gz.verified.json','fast4b_uploaded_verified.json']:
 p=r/name
 if p.is_file():out[name]=json.loads(p.read_bytes())
parts=list((r/'fast4b_upload_parts').glob('*.bin'))
out['fast4b_uploaded_parts']={'count':len(parts),'bytes':sum(p.stat().st_size for p in parts)}
try:
 with urllib.request.urlopen('http://127.0.0.1:19321/health',timeout=2) as response:
  out['fast4b_model_health']=json.load(response)
except Exception as error:
 out['fast4b_model_health']={'ready':False,'error_type':type(error).__name__}
for name,cmd in [('gpu',['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader']),('compute',['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader']),('tmux',['tmux','list-sessions'])]:
 x=subprocess.run(cmd,capture_output=True,text=True);out[name]=x.stdout
print(json.dumps(out))
PY
