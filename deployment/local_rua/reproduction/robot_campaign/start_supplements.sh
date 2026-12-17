set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-supplements "bash '$RC_CODE/install_supplements.sh' > '$RC_CODE/logs/supplements.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/supplements.exit'"
