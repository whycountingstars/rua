set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-assets-parallel "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/parallel_asset.py' > '$RC_CODE/logs/assets_parallel.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/assets_parallel.exit'"
tail -n 8 "$RC_CODE/logs/packages_http.log"
