set -eu
date -u
nvidia-smi --query-gpu=index,uuid,pci.bus_id,name,memory.used,memory.total,utilization.gpu --format=csv || true
nvidia-smi --query-compute-apps=pid,gpu_uuid,process_name,used_gpu_memory --format=csv || true
ls -l /dev/nvidia* 2>/dev/null || true
command -v isee || true
tmux list-sessions 2>/dev/null || true
ps -u "$(id -u)" -o pid,args | grep -E 'serve_coder|vla.*serve|rua.*B_' | grep -v grep || true
ls -l /home/wangxiaoyu/rua/checkpoints/coder4b/model.safetensors /home/wangxiaoyu/rua/checkpoints/coder4b/model-00001-of-00001.safetensors /home/wangxiaoyu/rua/logs/coder_download_complete.json /mnt/conda/wangxiaoyu/rua/coder-env/bin/python 2>/dev/null || true
cat /home/wangxiaoyu/rua/logs/coder_environment.json
