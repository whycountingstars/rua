set -eu
date -Iseconds
tmux ls || true
du -sh /mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts /home/wangxiaoyu/rua/checkpoints/pi05_libero_130 2>/dev/null || true
tail -n 5 /home/wangxiaoyu/rua/logs/download_parallel.log 2>/dev/null || true
tail -n 5 /home/wangxiaoyu/rua/logs/download_curl.log 2>/dev/null || true
tail -n 8 /home/wangxiaoyu/rua/logs/dependencies_small.log 2>/dev/null || true
tail -n 8 /home/wangxiaoyu/rua/logs/model.log 2>/dev/null || true
if test -f /home/wangxiaoyu/rua/logs/inference_smoke.json; then cat /home/wangxiaoyu/rua/logs/inference_smoke.json; fi
nvidia-smi --query-gpu=index,uuid,name,memory.used,memory.total,utilization.gpu --format=csv
