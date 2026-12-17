set -eu
tmux new-session -d -s rua-repair '. /usr/local/bin/SCI_NET on >/dev/null; /mnt/conda/wangxiaoyu/rua/env/bin/python /home/wangxiaoyu/rua/repair_checkpoint_prefixes.py > /home/wangxiaoyu/rua/logs/repair.log 2>&1'
echo RUA_PREFIX_REPAIR_STARTED
