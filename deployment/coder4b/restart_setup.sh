set -eu
if tmux has-session -t rua-coder-setup 2>/dev/null; then echo CODER_SETUP_STILL_RUNNING; exit 2; fi
tmux new-session -d -s rua-coder-setup 'bash /home/wangxiaoyu/rua/setup_coder.sh >> /home/wangxiaoyu/rua/logs/coder_setup.log 2>&1'
echo SETUP_RESTARTED
