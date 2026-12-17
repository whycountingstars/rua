set -eu
mkdir -p /home/wangxiaoyu/rua/logs
if ! tmux has-session -t rua-coder-download 2>/dev/null; then
  tmux new-session -d -s rua-coder-download '. /usr/local/bin/SCI_NET on >/dev/null; python3 -u /home/wangxiaoyu/rua/download_coder.py > /home/wangxiaoyu/rua/logs/coder_download.log 2>&1'
fi
if ! tmux has-session -t rua-coder-setup 2>/dev/null; then
  tmux new-session -d -s rua-coder-setup 'bash /home/wangxiaoyu/rua/setup_coder.sh > /home/wangxiaoyu/rua/logs/coder_setup.log 2>&1'
fi
tmux list-sessions
