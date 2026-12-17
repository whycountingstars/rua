set -eu
date -u
tail -c 4000 /home/wangxiaoyu/rua/task_fit_20261209_v1/service.log
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv
