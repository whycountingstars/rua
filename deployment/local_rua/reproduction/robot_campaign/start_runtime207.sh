set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-runtime-207 "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/download_runtime.py' > '$RC_CODE/logs/runtime207.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/runtime207.exit'"
