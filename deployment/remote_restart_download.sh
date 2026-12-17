set -eu
tmux new-session -d -s rua-download-curl '. /usr/local/bin/SCI_NET on >/dev/null; /mnt/conda/wangxiaoyu/rua/env/bin/python /home/wangxiaoyu/rua/parallel_checkpoint.py > /home/wangxiaoyu/rua/logs/download_curl.log 2>&1'
echo RUA_CURL_RANGE_DOWNLOAD_STARTED
