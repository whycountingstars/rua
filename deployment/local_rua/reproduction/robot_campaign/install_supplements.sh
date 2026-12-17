set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
while [ ! -f "$RC_CODE/offline_install_v2.exit" ]; do sleep 3; done
test "$(cat "$RC_CODE/offline_install_v2.exit")" = 0
export CUDA_VISIBLE_DEVICES=''
flock "$RC_CODE/env_install.lock" "$RC_ENV/env/bin/python" -u "$RC_CODE/install_supplement.py" --archive B_small_closure_v1.tar --sha256 3a9a42bcff1bcba5f35d41dd89e8b57ee19440f2f4c23b7026008b008a74ff27
flock "$RC_CODE/env_install.lock" "$RC_ENV/env/bin/python" -u "$RC_CODE/install_supplement.py" --archive B_small_closure_patch_v1_to_v2.tar --sha256 ce5a65b337c7cbdf3d0b72613f459b8e545b5fd4f7022dffec09ac7b7c0a9b32
