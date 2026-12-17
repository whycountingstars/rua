python3 - <<'PY'
import hashlib,json,pathlib,subprocess
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
p=r/'official_libero_assets_manifest.json'
m=json.loads(p.read_bytes())
out={'asset_manifest_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'asset_manifest_len':len(m),'omitted':[x for x in m if x.get('omitted_nonruntime')]}
for name in ['overnight_20261212/run_fast_model_v1.sh','overnight_20261212/fast_model_queue_v1.log','overnight_20261212/observe_profile_v2/phases/observe_phases.jsonl','overnight_20261212/fast_service_failed.json']:
 p=r/name
 if p.is_file():out[name]=p.read_text()[-6000:]
x=subprocess.run(['nvidia-smi','--query-gpu=uuid,name,memory.total,memory.used','--format=csv,noheader'],text=True,capture_output=True)
out['gpu']=x.stdout
print(json.dumps(out))
PY
