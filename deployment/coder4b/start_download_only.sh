set -eu
if tmux has-session -t rua-coder-download 2>/dev/null; then echo DOWNLOAD_ALREADY_RUNNING; exit 2; fi
tmux new-session -d -s rua-coder-download '. /usr/local/bin/SCI_NET use us1 >/dev/null; python3 -u /home/wangxiaoyu/rua/download_coder.py >> /home/wangxiaoyu/rua/logs/coder_download.log 2>&1'
echo DOWNLOAD_OWNER_STARTED
