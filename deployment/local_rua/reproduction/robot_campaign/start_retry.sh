set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-packages "flock '$RC_CODE/env_install.lock' bash '$RC_CODE/retry_packages.sh' > '$RC_CODE/logs/packages.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/packages.exit'"
