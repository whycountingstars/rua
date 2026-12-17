set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-plain-ranges-207 "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/parallel_asset_plain.py' > '$RC_CODE/logs/objects_plain207.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/objects_plain207.exit'"
