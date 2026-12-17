set -eu
for route in us1 us2 us3 hk1; do
 . /usr/local/bin/SCI_NET use "$route" >/dev/null
 (curl -q -sSL --range 0-1023 --connect-timeout 5 --max-time 12 -o /dev/null -w "$route status=%{http_code} bytes=%{size_download} time=%{time_total}\n" 'https://huggingface.co/DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B/resolve/0f8014190d645392e9da2859f087e7b200849935/model-extra-00001.safetensors' || true) &
done
wait
