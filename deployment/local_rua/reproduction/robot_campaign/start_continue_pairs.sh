set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-pairs "bash '$RC_CODE/continue_pairs.sh' > '$RC_CODE/logs/continue_pairs.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/continue_pairs.exit'"
