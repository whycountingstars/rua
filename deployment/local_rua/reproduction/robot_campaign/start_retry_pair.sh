set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-pair-retry "bash '$RC_CODE/retry_pair_and_replays.sh' > '$RC_CODE/logs/pair_retry.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/pair_retry.exit'"
