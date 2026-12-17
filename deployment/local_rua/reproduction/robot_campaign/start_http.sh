set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-http "flock '$RC_CODE/env_install.lock' bash '$RC_CODE/packages_http.sh' > '$RC_CODE/logs/packages_http.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/packages_http.exit'"
tail -n 6 "$RC_CODE/logs/assets.log"
tail -n 6 "$RC_CODE/logs/toolkit.log"
