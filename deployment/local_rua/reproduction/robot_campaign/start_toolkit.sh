set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-toolkit "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/install_toolkit.py' > '$RC_CODE/logs/toolkit.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/toolkit.exit'"
date --iso-8601=seconds
tail -n 8 "$RC_CODE/logs/packages.log"
tail -n 6 "$RC_CODE/logs/assets.log"
ls -lh "$RC_CODE/campaign_sources.tar.gz"
