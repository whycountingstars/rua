set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
if [ -f "$RC_CODE/bootstrap.exit" ]; then cat "$RC_CODE/bootstrap.exit"; fi
tail -n 35 "$RC_CODE/logs/bootstrap.log"
du -sh "$RC_ENV"
nvidia-smi --query-gpu=index,uuid,name,memory.used,memory.total,utilization.gpu --format=csv,noheader
