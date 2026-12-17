set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-prepare-200 "flock '$RC_CODE/env_install.lock' bash '$RC_CODE/bootstrap.sh' > '$RC_CODE/logs/bootstrap200.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/bootstrap200.exit'"
tmux list-sessions -F '#S' -f '#{==:#{session_name},rua-rc-prepare-200}'
