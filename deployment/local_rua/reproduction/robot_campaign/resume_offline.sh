set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-offline-v2 "CUDA_VISIBLE_DEVICES='' flock '$RC_CODE/env_install.lock' '$RC_ENV/env/bin/python' -u '$RC_CODE/install_offline_v2.py' > '$RC_CODE/logs/offline_install_v2.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/offline_install_v2.exit'"
