set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-toolkit-local "bash '$RC_CODE/accept_toolkit.sh' > '$RC_CODE/logs/toolkit_local.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/toolkit_local.exit'"
