set -uo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT=$RC_CODE/overnight_20261212
cd "$RC_CODE"
while [ ! -f "$RC_OUT/B_official_libero_assets.tar.gz.verified.json" ]; do sleep 10; done
python3 "$RC_CODE/build_fast_libero_overlay.py" > "$RC_OUT/fast_libero_overlay_build_v1.log" 2>&1
RC_BUILD_STATUS=$?
printf '%s\n' "$RC_BUILD_STATUS" > "$RC_OUT/fast_libero_overlay_build_v1.exit"
if [ "$RC_BUILD_STATUS" -ne 0 ]; then exit "$RC_BUILD_STATUS"; fi
bash "$RC_CODE/probe_fast_original_sim_v4.sh" > "$RC_OUT/fast_original_sim_probe_v4.log" 2>&1
printf '%s\n' "$?" > "$RC_OUT/fast_original_sim_probe_v4.exit"
