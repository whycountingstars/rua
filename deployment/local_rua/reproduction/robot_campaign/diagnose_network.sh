set -u
date --iso-8601=seconds
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
for rc_job in packages assets toolkit; do
  printf '%s\n' "$rc_job"
  if [ -f "$RC_CODE/$rc_job.exit" ]; then cat "$RC_CODE/$rc_job.exit"; fi
  tail -n 6 "$RC_CODE/logs/$rc_job.log"
done
ls -lh "$RC_CODE/campaign_sources.tar.gz"
for route in us1 us2 us3 hk1; do
  . /usr/local/bin/SCI_NET use "$route" >/dev/null
  printf 'ROUTE %s\n' "$route"
  curl -q -s -o /dev/null --connect-timeout 3 --max-time 6 -w 'files=%{http_code}\n' 'https://files.pythonhosted.org/' 2>/dev/null || true
  curl -q -s -o /dev/null --connect-timeout 3 --max-time 6 -w 'pypi=%{http_code}\n' 'https://pypi.org/simple/numpy/' 2>/dev/null || true
done
