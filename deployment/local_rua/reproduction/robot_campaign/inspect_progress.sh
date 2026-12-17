set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
hostname
for name in offline_install_v2 supplements runtime207 torch_alt207 build_runtime; do
  if [ -f "$RC_CODE/$name.exit" ]; then cat "$RC_CODE/$name.exit"; fi
  if [ -f "$RC_CODE/logs/$name.log" ]; then tail -n 6 "$RC_CODE/logs/$name.log"; fi
done
tmux list-sessions 2>/dev/null || true
nvidia-smi --query-gpu=uuid,name,memory.used,memory.total,utilization.gpu --format=csv,noheader
nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory --format=csv,noheader
python3 - <<'PY'
import json,pathlib
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
if (r/'runtime_wheels').is_dir():
 print(json.dumps({'runtime_bytes':sum(p.stat().st_size for p in (r/'runtime_wheels').glob('*.whl')), 'verified':len(list((r/'runtime_wheels').glob('*.verified.json')))}))
for name in ['offline_install_report.json','runtime_download_verified.json']:
 if (r/name).is_file(): print(name,(r/name).read_text()[-700:])
PY
