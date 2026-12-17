set -eu
TASK=/home/wangxiaoyu/rua/worker_b
NAME=${1:-B_20261203_r3}
case "$NAME" in B_*) ;; *) echo INVALID_B_RUN_NAME; exit 1;; esac
case "$NAME" in *[!a-zA-Z0-9_]*) echo INVALID_B_RUN_NAME; exit 1;; esac
RUN=/home/wangxiaoyu/rua/logs/$NAME
test ! -e "$RUN"
mkdir "$RUN"
nvidia-smi --query-gpu=index,uuid,name,memory.used,memory.total,utilization.gpu --format=csv > "$RUN/gpu_before.csv"
nvidia-smi --query-compute-apps=pid,gpu_uuid,process_name,used_gpu_memory --format=csv > "$RUN/processes_before.csv"
python3 - <<'PY'
import subprocess
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used','--format=csv,noheader,nounits'],text=True)
usage={int(r.split(',')[0]):int(r.split(',')[1]) for r in rows.splitlines()}
assert usage.get(0,99999)<100, 'GPU 0 is no longer idle'
PY
tmux new-session -d -s rua-B-coder-20261203 "export CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false; timeout --signal=TERM --kill-after=20s 2700 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u /home/wangxiaoyu/rua/worker_b/serve_coder.py --port 18839 --context 4096 --max-input-tokens 2048 --max-new-tokens 512 --max-time-s 90 --weight-memory-gib 18 --run-dir $RUN > $RUN/model.log 2>&1"
echo B_START_REQUESTED
