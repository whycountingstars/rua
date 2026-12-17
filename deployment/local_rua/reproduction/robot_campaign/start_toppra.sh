set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-toppra-v2 "bash '$RC_CODE/retry_toppra.sh' > '$RC_CODE/logs/toppra_v2.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/toppra_v2.exit'"
