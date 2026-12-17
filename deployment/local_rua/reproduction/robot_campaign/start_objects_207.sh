set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-rc-objects-207 "source /usr/local/bin/SCI_NET use us2 >/dev/null; cd '$RC_CODE'; python3 -u -c \"from download_assets import download,FILES; download('objects.zip',FILES['objects.zip'])\" > '$RC_CODE/logs/objects207.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/objects207.exit'"
