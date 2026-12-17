set -eu
if tmux has-session -t rua-dependencies 2>/dev/null; then tmux send-keys -t rua-dependencies C-c; fi
if tmux has-session -t rua-download 2>/dev/null; then tmux send-keys -t rua-download C-c; fi
tmux new-session -d -s rua-dependencies-small '. /usr/local/bin/SCI_NET on >/dev/null; export UV_CACHE_DIR=/mnt/conda/wangxiaoyu/rua/cache/uv; /mnt/conda/wangxiaoyu/vla/tools/uv/bin/uv pip install --no-deps --python /mnt/conda/wangxiaoyu/rua/env/bin/python ray==2.47.1 accelerate==1.12.0 torchdata==0.11.0 hydra-core==1.3.2 > /home/wangxiaoyu/rua/logs/dependencies_small.log 2>&1'
echo RUA_UNBOUNDED_DEPENDENCY_RESOLUTION_STOPPED
