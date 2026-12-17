set -eu
ROOT=/home/wangxiaoyu/rua
JOB=/mnt/conda/wangxiaoyu/rua/dec09-stagevision-a
GPU=GPU-bdfa078e-b5c8-546a-29a2-ea39968639db
PORT=18831
if tmux has-session -t rua-dec09-stagevision-a 2>/dev/null; then exit 6; fi
USAGE=$(nvidia-smi --id=$GPU --query-gpu=memory.used --format=csv,noheader,nounits)
[ $USAGE -lt 100 ]
if nvidia-smi --query-compute-apps=gpu_uuid --format=csv,noheader | grep -Fxq $GPU; then exit 7; fi
if ss -ltn | grep -q "127.0.0.1:$PORT "; then exit 8; fi
mkdir -p $JOB

tmux new-session -d -s rua-dec09-stagevision-a "export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$GPU OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false; exec timeout --signal=TERM --kill-after=20s 1200 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u $JOB/serve_coder.py --port $PORT --run-dir $JOB --weight-memory-gib 9 --max-new-tokens 64 --max-time-s 20 --image-max-pixels 262144 > $JOB/service_isolated.log 2>&1"
printf 'launched %s on GPU %s\n' $PORT $GPU

