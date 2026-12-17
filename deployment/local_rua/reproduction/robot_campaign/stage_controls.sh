set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
cd "$RC_CODE"
tar -xzf control_sources.tar.gz
cp bridge/compile_once_entry.py compile_once_entry.py
"$RC_ENV/env/bin/python" compile_once_entry.py prepare --source sources/B_CompileOnce --tarball robotwin-official-6dde571.tar.gz --work-root "$RC_CODE/R_pilot" --assets "$RC_CODE/assets" --seeds 100001 100002 100003
"$RC_ENV/env/bin/python" control/stage_matched.py --work-root "$RC_CODE/R_pilot"
"$RC_ENV/env/bin/python" control/verify_matched.py
"$RC_ENV/env/bin/python" compile_once_entry.py worker --work-root "$RC_CODE/F_pilot" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" --device-uuid GPU-76ea1327-2a7b-0587-1f42-794c26c99479 --operation materialize --seed 100001
