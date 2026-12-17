set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
mkdir -p "$RC_CODE/logs" "$RC_ENV"
if tmux has-session -t rua-rc-prepare 2>/dev/null; then
    printf 'existing campaign bootstrap session retained\n'
else
    tmux new-session -d -s rua-rc-prepare "bash '$RC_CODE/bootstrap.sh' > '$RC_CODE/logs/bootstrap.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/bootstrap.exit'"
fi
tmux list-sessions -F '#S' -f '#{==:#{session_name},rua-rc-prepare}'
