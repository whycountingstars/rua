set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-f-pilot "for stage in build_runtime_v2 toppra_v2; do while [ ! -f '$RC_CODE/'\"\$stage\"'.exit' ]; do sleep 3; done; if [ \"\$(cat '$RC_CODE/'\"\$stage\"'.exit')\" != 0 ]; then printf 'prerequisite_failed:%s\\n' \"\$stage\" > '$RC_CODE/logs/f_pilot.log'; printf '1\\n' > '$RC_CODE/f_pilot.exit'; exit 1; fi; done; bash '$RC_CODE/run_f_pilot.sh' GPU-4adf067f-bd30-4574-7589-70f416641e1c > '$RC_CODE/logs/f_pilot.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/f_pilot.exit'"
