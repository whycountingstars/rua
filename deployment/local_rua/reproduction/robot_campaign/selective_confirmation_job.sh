set -uo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
"$RC_ENV/env/bin/python" "$RC_CODE/selective_confirmation_experiment.py" \
  --root "$RC_CODE" --plan "$RC_CODE/selective_confirmation_plan.json" \
  --development-review "$RC_CODE/selective_development_review_111539.json" \
  --out "$RC_CODE/overnight_20261212/selective_confirmation_v1" \
  --uuid GPU-f500bc79-b91d-2603-82e4-6ff7068fa9cf \
  > "$RC_CODE/overnight_20261212/selective_confirmation_v1.log" 2>&1
printf '%s\n' "$?" > "$RC_CODE/overnight_20261212/selective_confirmation_v1.exit"
