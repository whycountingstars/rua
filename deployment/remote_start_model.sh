set -eu
if ! test -f /home/wangxiaoyu/rua/logs/download_complete.json; then echo CHECKPOINT_NOT_VERIFIED; exit 2; fi
if tmux has-session -t rua-pi05 2>/dev/null; then echo RUA_MODEL_ALREADY_RUNNING; exit 0; fi
tmux new-session -d -s rua-pi05 '. /usr/local/bin/SCI_NET on >/dev/null; timeout --signal=TERM --kill-after=30s 3600 /mnt/conda/wangxiaoyu/rua/env/bin/python /home/wangxiaoyu/rua/serve_remote.py > /home/wangxiaoyu/rua/logs/model.log 2>&1'
echo RUA_MODEL_START_REQUESTED
