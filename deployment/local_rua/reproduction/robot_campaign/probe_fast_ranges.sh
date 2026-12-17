set -u
source /usr/local/bin/SCI_NET use us2 >/dev/null
python3 - <<'PY'
import concurrent.futures,hashlib,json,time,urllib.request
def probe(host):
 started=time.monotonic()
 url=f'https://{host}/Haodong082399/Fast-RUA-4B-SFT/resolve/80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101/model.safetensors?download=true'
 request=urllib.request.Request(url,headers={'Range':'bytes=0-65535'})
 try:
  with urllib.request.urlopen(request,timeout=20) as r:
   data=r.read(65537)
   return dict(host=host,status=r.status,range=r.headers.get('Content-Range'),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),seconds=time.monotonic()-started)
 except Exception as e:return dict(host=host,error=type(e).__name__,seconds=time.monotonic()-started)
with concurrent.futures.ThreadPoolExecutor(2) as pool:results=list(pool.map(probe,['huggingface.co','hf-mirror.com']))
print(json.dumps(results))
PY
