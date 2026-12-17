set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_DELIVERY=$RC_CODE/overnight_20261212/logiv_delivery
tmux new-session -d -s rua-logiv-build-20261212 "'$RC_ENV/env/bin/python' '$RC_DELIVERY/B_bridge/build_symbolic_tools.py' --dependencies '$RC_DELIVERY/logiv_dependencies' --work '$RC_CODE/overnight_20261212/logiv_tools_v1' --logiv-source '$RC_DELIVERY/LOGIV' --execute > '$RC_CODE/overnight_20261212/logiv_build_v1.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/overnight_20261212/logiv_build_v1.exit'"
tmux list-sessions
