set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-assets "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/download_assets.py' > '$RC_CODE/logs/assets.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/assets.exit'"
tail -n 12 "$RC_CODE/logs/bootstrap200.log"
