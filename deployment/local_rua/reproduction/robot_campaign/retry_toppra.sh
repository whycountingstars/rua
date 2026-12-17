set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_VISIBLE_DEVICES=''
while [ ! -f "$RC_CODE/supplements.exit" ]; do sleep 3; done
test "$(cat "$RC_CODE/supplements.exit")" = 0
flock "$RC_CODE/env_install.lock" "$RC_ENV/env/bin/python" -m pip wheel --no-index --no-deps --no-build-isolation "$RC_CODE/offline_v2/logiv_dependencies/toppra-0.6.3.tar.gz" --wheel-dir "$RC_CODE/built_wheels" > "$RC_CODE/logs/build_toppra_v2.log" 2>&1
flock "$RC_CODE/env_install.lock" "$RC_ENV/env/bin/python" -m pip install --no-index --no-deps "$RC_CODE"/built_wheels/toppra*.whl > "$RC_CODE/logs/install_toppra_v2.log" 2>&1
