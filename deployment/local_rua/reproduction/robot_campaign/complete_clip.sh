set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_VISIBLE_DEVICES=''
while [ ! -f "$RC_CODE/build_runtime_v2.exit" ]; do sleep 3; done
flock "$RC_CODE/env_install.lock" "$RC_ENV/env/bin/python" -u "$RC_CODE/install_supplement.py" --archive clip_dependencies.tar --sha256 6102ed19b1e9d2e20bfcb883cdfdb1b73bc6d599b907b9f33ab33cd62d9fa2e8
"$RC_ENV/env/bin/python" -c "import clip,curobo; from curobo.wrap.reacher.motion_gen import MotionGen; print(clip.__file__,curobo.__file__)"
