set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-fast4b-download-v2-20261212 "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/download_fast4b.py' > '$RC_CODE/overnight_20261212/fast4b_download_v2.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/overnight_20261212/fast4b_download_v2.exit'"
tmux list-sessions
