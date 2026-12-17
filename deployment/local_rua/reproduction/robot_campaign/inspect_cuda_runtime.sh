set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
nvidia-smi --query-gpu=uuid,name,driver_version,memory.used --format=csv,noheader
nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory --format=csv,noheader
ps -u "$(id -un)" -o pid,ppid,etime,pcpu,stat,args | rg 'compile_once_entry.py|ptxas|nvcc|cicc' | cut -c 1-250 || true
tail -n 35 "$RC_CODE/logs/f_actual_v2.log"
ldconfig -p | rg 'libcuda.so|libnvidia-ptxjitcompiler' || true
python3 - <<'PY'
import pathlib,json
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
for p in (r/'F_pilot/campaign/logs').glob('materialize*'):
 print(p.name,p.read_text()[-5000:])
for p in (r/'F_pilot/campaign/splits').glob('*.json'): print('split',p.name)
PY
