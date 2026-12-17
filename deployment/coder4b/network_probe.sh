set -eu
. /usr/local/bin/SCI_NET on >/dev/null
for host in huggingface.co hf-mirror.com; do
  (curl -q -sSL --connect-timeout 10 --max-time 35 --range 0-1023 -o /dev/null -w "$host status=%{http_code} bytes=%{size_download} time=%{time_total}\n" "https://$host/DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B/resolve/0f8014190d645392e9da2859f087e7b200849935/model.safetensors" || true) &
done
wait
tail -n 22 /home/wangxiaoyu/rua/logs/coder_setup.log
