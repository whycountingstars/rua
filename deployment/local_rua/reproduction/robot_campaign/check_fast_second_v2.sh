ps -ef | grep -E 'fast_original_policy_v4|rua_harness.benches.run' | grep -v grep || true
for f in /home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_original_queue_v4.log; do tail -20 "$f"; done
