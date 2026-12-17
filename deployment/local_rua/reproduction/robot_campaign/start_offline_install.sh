set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-offline "while [ \"\$(stat -c%s '$RC_CODE/B_offline_cp310_linux_v2.tar' 2>/dev/null)\" != 820275200 ]; do sleep 5; done; flock '$RC_CODE/env_install.lock' '$RC_ENV/env/bin/python' -u '$RC_CODE/install_offline.py' > '$RC_CODE/logs/offline_install.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/offline_install.exit'"
