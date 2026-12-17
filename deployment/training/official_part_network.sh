set -eu
PART_OFFICIAL=/home/wangxiaoyu/rua/part_a_20261209/official
mkdir -p "$PART_OFFICIAL"
for route in direct us1 hk1; do
 if [ "$route" = direct ]; then
  unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
 else
  . /usr/local/bin/SCI_NET use "$route" >/dev/null
 fi
 export PART_ROUTE="$route"
 timeout 18 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u - <<'PY' || true
import concurrent.futures,json,os,urllib.request
urls=[
 'https://dl.fbaipublicfiles.com/paco/models/r50_fpn_lvis.pth',
 'https://drive.usercontent.google.com/download?id=1SK0HsYXBcTvprFAxqxH-lgpkgV67B4UZ&export=download&confirm=t',
 'https://huggingface.co/facebook/dinov2-small/resolve/main/config.json']
def get(url):
 try:
  request=urllib.request.Request(url,headers={'Range':'bytes=0-1023'})
  with urllib.request.urlopen(request,timeout=10) as response:
   raw=response.read(1024)
   return {'route':os.environ['PART_ROUTE'],'url':url,'status':response.status,
    'bytes':len(raw),'content_range':response.headers.get('Content-Range')}
 except Exception as exc:return {'route':os.environ['PART_ROUTE'],'url':url,'error':str(exc)}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 for row in pool.map(get,urls):print(json.dumps(row),flush=True)
PY
done
timeout 10 bash -lc 'command -v g++; command -v ninja; ls /usr/bin/g++*'
