set -u
date --iso-8601=seconds
python3 - <<'PY'
import pathlib,json
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
for name in ['pair_retry','replays_v1']:
 p=r/(name+'.exit'); log=r/'logs'/(name+'.log')
 print(json.dumps({'stage':name,'exit':p.read_text().strip() if p.exists() else None,'tail':log.read_text()[-2000:] if log.exists() else None}))
for branch in ['F_pilot','R_pilot']:
 c=r/branch/'campaign'; p=c/'results/episodes.jsonl'
 print(branch,'splits',[q.name for q in (c/'splits').glob('*.json')])
 if p.exists():
  for line in p.read_text().splitlines():
   row=json.loads(line)
   print(json.dumps({k:row.get(k) for k in ['episode_id','seed','layout_sha256','layout_replay_match','success','official_success','failure_class','infra_failure','infra_reason','primitive_calls','sim_seconds','remote_wall_seconds','self_report']}))
 for q in sorted((c/'evidence').glob('*/matched_policy.jsonl')): print(q.name,q.read_text()[-2000:])
PY
nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory --format=csv,noheader
