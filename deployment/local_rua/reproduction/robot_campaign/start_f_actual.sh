set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-f-actual "bash '$RC_CODE/run_f_pilot.sh' GPU-4adf067f-bd30-4574-7589-70f416641e1c > '$RC_CODE/logs/f_actual.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/f_actual.exit'"
