set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
for rc_file in bootstrap200 assets; do
  printf '%s\n' "$rc_file"
  if [ -f "$RC_CODE/$rc_file.exit" ]; then cat "$RC_CODE/$rc_file.exit"; fi
  tail -n 12 "$RC_CODE/logs/$rc_file.log"
done
du -sh "$RC_CODE/downloads" /mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
