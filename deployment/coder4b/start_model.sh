set -eu
nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total,utilization.gpu --format=csv
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv
test -f /home/wangxiaoyu/rua/logs/coder_download_complete.json
test -f /home/wangxiaoyu/rua/logs/coder_environment.json
if tmux has-session -t rua-coder-model 2>/dev/null; then echo CODER_ALREADY_RUNNING; exit 0; fi
# Check the selected indices again immediately before claiming them.
python3 - <<'PY'
import subprocess
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used','--format=csv,noheader,nounits'],text=True)
usage={int(r.split(',')[0]):int(r.split(',')[1]) for r in rows.splitlines()}
assert all(usage.get(i,99999)<100 for i in (1,2,3)), 'Selected GPUs no longer idle; choose different devices explicitly'
PY
tmux new-session -d -s rua-coder-model 'export CUDA_VISIBLE_DEVICES=1,2,3 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false; timeout --signal=TERM --kill-after=20s 3600 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u /home/wangxiaoyu/rua/serve_coder.py --max-new-tokens 8192 --max-time-s 120 --weight-memory-gib 3 > /home/wangxiaoyu/rua/logs/coder_model.log 2>&1'
echo CODER_START_REQUESTED
