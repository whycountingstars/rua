set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
for rc_job in packages_http assets toolkit; do
  printf '%s\n' "$rc_job"
  if [ -f "$RC_CODE/$rc_job.exit" ]; then cat "$RC_CODE/$rc_job.exit"; fi
  tail -n 12 "$RC_CODE/logs/$rc_job.log"
done
ls -lh "$RC_CODE/campaign_sources.tar.gz"
