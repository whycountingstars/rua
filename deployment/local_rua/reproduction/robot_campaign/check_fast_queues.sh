tmux list-sessions || true
for f in /home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_*_queue_v4.log; do echo "=== $f"; tail -8 "$f"; done
