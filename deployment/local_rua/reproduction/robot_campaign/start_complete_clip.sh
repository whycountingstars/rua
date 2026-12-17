set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-clip-complete "bash '$RC_CODE/complete_clip.sh' > '$RC_CODE/logs/clip_complete.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/clip_complete.exit'"
