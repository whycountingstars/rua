set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
tail -n 15 "$RC_CODE/logs/assets_parallel.log"
if [ -f "$RC_CODE/assets_parallel.exit" ]; then cat "$RC_CODE/assets_parallel.exit"; fi
du -sh "$RC_CODE/downloads/object_parts"
tail -n 8 "$RC_CODE/logs/packages_http.log"
