set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
cd "$RC_CODE"
tar -xzf campaign_sources.tar.gz
"$RC_ENV/env/bin/python" compile_once_entry.py prepare --source sources/B_CompileOnce --tarball robotwin-official-6dde571.tar.gz --work-root "$RC_CODE/F_pilot" --assets "$RC_CODE/assets" --seeds 100001 100002 100003
date --iso-8601=seconds
tail -n 12 logs/packages_http.log
tail -n 12 logs/assets.log
ls -lh downloads
