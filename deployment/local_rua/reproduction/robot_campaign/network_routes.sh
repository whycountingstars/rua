set -u
for route in us1 us2 hk1; do
  . /usr/local/bin/SCI_NET use "$route" >/dev/null
  printf 'ROUTE %s\n' "$route"
  curl -q -L -s -o /dev/null --connect-timeout 4 --max-time 9 -w 'pypi=%{http_code}\n' https://pypi.org/simple/uv/ || true
  curl -q -L -s -o /dev/null --connect-timeout 4 --max-time 9 -w 'hf=%{http_code}\n' https://huggingface.co/api/datasets/TianxingChen/RoboTwin2.0/tree/main || true
done
