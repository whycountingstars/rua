ROOT=/home/wangxiaoyu/rua/robot_campaign_20261211
OUT=$ROOT/overnight_20261212
tmux kill-session -t rua-fast-shared-v4-20261212 2>/dev/null || true
tmux new-session -d -s rua-fast-shared-v4-20261212 "bash $ROOT/start_fast_shared_v4.sh > $OUT/fast_shared_queue_v4.log 2>&1"
echo shared_launch_requested
