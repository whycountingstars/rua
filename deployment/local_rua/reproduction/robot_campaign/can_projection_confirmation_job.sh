set -uo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
"$RC_ENV/env/bin/python" "$RC_CODE/can_projection_confirmation.py" \
 --root "$RC_CODE" --plan "$RC_CODE/can_projection_confirmation_plan.json" \
 --development-review "$RC_CODE/projection_development_review_112729.json" \
 --out "$RC_CODE/overnight_20261212/can_projection_confirmation_v1" --projection \
 --uuid GPU-4662e770-186a-a14f-9854-e8d235afccef \
 > "$RC_CODE/overnight_20261212/can_projection_confirmation_v1.log" 2>&1
printf '%s\n' "$?" > "$RC_CODE/overnight_20261212/can_projection_confirmation_v1.exit"
