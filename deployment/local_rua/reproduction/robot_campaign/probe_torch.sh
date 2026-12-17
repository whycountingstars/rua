set -u
. /usr/local/bin/SCI_NET use us2 >/dev/null
python3 - <<'PY'
import json,urllib.request,urllib.error,time
url='https://download-r2.pytorch.org/whl/cu128/torch-2.8.0%2Bcu128-cp310-cp310-manylinux_2_28_x86_64.whl'
try:
    start=time.monotonic()
    req=urllib.request.Request(url,headers={'Range':'bytes=0-1023'})
    with urllib.request.urlopen(req,timeout=15) as r:
        data=r.read(1024)
        print(json.dumps(dict(status=r.status,range=r.headers.get('Content-Range'),magic=data[:8].hex(),seconds=time.monotonic()-start)))
except Exception as e:
    print(json.dumps(dict(error=type(e).__name__,reason_type=type(getattr(e,'reason',None)).__name__,code=getattr(e,'code',None))))
PY
