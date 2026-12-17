set -eu
if tmux has-session -t rua-setup 2>/dev/null; then tmux send-keys -t rua-setup C-c; fi
tmux new-session -d -s rua-download-curl '. /usr/local/bin/SCI_NET on >/dev/null; /mnt/conda/wangxiaoyu/rua/env/bin/python /home/wangxiaoyu/rua/parallel_checkpoint.py > /home/wangxiaoyu/rua/logs/download_curl.log 2>&1'
tmux new-session -d -s rua-dependencies-small '. /usr/local/bin/SCI_NET on >/dev/null; export UV_CACHE_DIR=/mnt/conda/wangxiaoyu/rua/cache/uv; /mnt/conda/wangxiaoyu/vla/tools/uv/bin/uv pip install --no-deps --python /mnt/conda/wangxiaoyu/rua/env/bin/python ray==2.47.1 hydra-core==1.3.2 torchdata==0.11.0 accelerate==1.12.0 > /home/wangxiaoyu/rua/logs/dependencies_small.log 2>&1'
echo RUA_PARALLEL_DOWNLOAD_AND_DEPENDENCIES_STARTED
