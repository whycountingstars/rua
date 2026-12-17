set -eu
mkdir -p /home/wangxiaoyu/rua/logs
if tmux has-session -t rua-setup 2>/dev/null; then
  echo RUA_SETUP_ALREADY_RUNNING
else
  tmux new-session -d -s rua-setup 'bash /home/wangxiaoyu/rua/remote_setup.sh > /home/wangxiaoyu/rua/logs/setup.log 2>&1'
  echo RUA_SETUP_STARTED
fi
