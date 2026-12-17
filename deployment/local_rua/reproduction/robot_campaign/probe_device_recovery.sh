set -u
date --iso-8601=seconds
nvidia-smi --query-gpu=uuid,name,driver_version,memory.used,memory.total --format=csv,noheader
nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory --format=csv,noheader
tmux list-sessions 2>/dev/null || true
ls -l /dev/nvidia* 2>/dev/null || true
ps -u "$(id -un)" -o pid,etime,args | rg 'robot_campaign_20261211.*(worker|replay|matched|download)|record_replay.py' | cut -c 1-220 || true
