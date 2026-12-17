set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-r-actual "while [ ! -f '$RC_CODE/f_actual_v2.exit' ]; do sleep 3; done; if [ \"\$(cat '$RC_CODE/f_actual_v2.exit')\" != 0 ]; then printf 'F_infrastructure_failed\\n' > '$RC_CODE/logs/r_actual.log'; printf '1\\n' > '$RC_CODE/r_actual.exit'; exit 1; fi; bash '$RC_CODE/run_r_pilot.sh' GPU-4adf067f-bd30-4574-7589-70f416641e1c > '$RC_CODE/logs/r_actual.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/r_actual.exit'"
