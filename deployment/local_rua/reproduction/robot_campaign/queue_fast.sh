set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT=$RC_CODE/overnight_20261212
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
cat > "$RC_OUT/run_fast_model_v1.sh" <<'SH'
set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT=$RC_CODE/overnight_20261212
while [ ! -f "$RC_OUT/fast4b_uploaded_verified.json" ]; do sleep 10; done
cp -n "$RC_OUT"/fast_delivery/checkpoint_config/* "$RC_OUT/Fast-RUA-4B-SFT/"
RC_UUID=GPU-7bb12e58-504b-5087-3b96-36f762ff70a3
nvidia-smi -i "$RC_UUID" --query-gpu=uuid,memory.used,utilization.gpu --format=csv > "$RC_OUT/fast_model_resource_v1.csv"
if [ "$(nvidia-smi -i "$RC_UUID" --query-gpu=memory.used --format=csv,noheader,nounits)" -gt 256 ]; then
 printf '{"error":"assigned_model_GPU_not_free"}\n' > "$RC_OUT/fast_service_failed.json"
 exit 20
fi
if nvidia-smi --query-compute-apps=gpu_uuid,pid --format=csv,noheader | grep -q "^$RC_UUID"; then
 printf '{"error":"assigned_model_GPU_has_compute_process"}\n' > "$RC_OUT/fast_service_failed.json"
 exit 21
fi
set +e
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$RC_CODE/fast4b_service.py" \
 --checkpoint "$RC_OUT/Fast-RUA-4B-SFT" --device-uuid "$RC_UUID" \
 --out "$RC_OUT/fast_service_v1" --port 19321 > "$RC_OUT/fast_service_v1.log" 2>&1
RC_STATUS=$?
printf '%s\n' "$RC_STATUS" > "$RC_OUT/fast_service_v1.exit"
if [ "$RC_STATUS" -ne 0 ]; then
 printf '{"error":"exact_Fast_model_service_exit","returncode":%s}\n' "$RC_STATUS" > "$RC_OUT/fast_service_failed.json"
fi
SH
tmux new-session -d -s rua-fast-model-20261212 "bash '$RC_OUT/run_fast_model_v1.sh' > '$RC_OUT/fast_model_queue_v1.log' 2>&1"
tmux new-session -d -s rua-fast-shared-20261212 "while [ ! -f '$RC_OUT/projection_v1.exit' ]; do sleep 10; done; '$RC_ENV/env/bin/python' '$RC_CODE/fast_shared_experiment.py' --root '$RC_CODE' --out '$RC_OUT/fast_shared_v1' --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c > '$RC_OUT/fast_shared_v1.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_OUT/fast_shared_v1.exit'"
tmux list-sessions
