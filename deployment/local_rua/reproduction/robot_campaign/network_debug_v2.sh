set -u
. /usr/local/bin/SCI_NET use us2 >/dev/null
python3 - <<'PY'
import concurrent.futures,json,time,urllib.request,urllib.error
base='https://huggingface.co/datasets/TianxingChen/RoboTwin2.0/resolve/3dc3b798668feb99ac61cc9086d84cbcc3d79186/objects.zip'
nv='https://developer.download.nvidia.com/compute/cuda/redist/cuda_nvcc/linux-x86_64/cuda_nvcc-linux-x86_64-12.8.93-archive.tar.xz'
cases=[('hf_plain',base,125829120),('hf_fresh',base+'?download=true&rcfresh=1628',125829120),('nv_https',nv,0),('nv_http',nv.replace('https:','http:'),0)]
def probe(case):
    name,url,offset=case
    start=time.monotonic()
    try:
        req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{offset+1023}'})
        with urllib.request.urlopen(req,timeout=15) as response:
            data=response.read(1024)
            return dict(name=name,status=response.status,range=response.headers.get('Content-Range'),length=response.headers.get('Content-Length'),bytes=len(data),magic=data[:8].hex(),seconds=time.monotonic()-start)
    except urllib.error.HTTPError as e:
        return dict(name=name,error='HTTPError',status=e.code,seconds=time.monotonic()-start)
    except urllib.error.URLError as e:
        return dict(name=name,error=type(e.reason).__name__,errno=getattr(e.reason,'errno',None),seconds=time.monotonic()-start)
    except Exception as e:
        return dict(name=name,error=type(e).__name__,seconds=time.monotonic()-start)
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    print(json.dumps(list(pool.map(probe,cases)),indent=2))
PY
