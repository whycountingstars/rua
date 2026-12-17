import hashlib
import json
import time
import urllib.request
from pathlib import Path

BASE=Path('/home/wangxiaoyu/rua/worker_b9')
name='causal_conv1d-1.5.4+cu12torch2.7cxx11abiTRUE-cp311-cp311-linux_x86_64.whl'
url='https://github.com/Dao-AILab/causal-conv1d/releases/download/v1.5.4/'+name.replace('+','%2B')
path=BASE/name
before=time.perf_counter()
report=dict(url=url,path=str(path),status='failed')
try:
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    offset=path.stat().st_size if path.exists() else 0
    with path.open('ab') as target:
        while offset<151335834:
            end=min(offset+8*1024**2-1,151335833)
            request=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{end}'})
            with opener.open(request,timeout=20) as response:
                assert response.status==206
                raw=response.read()
                assert len(raw)==end-offset+1
                target.write(raw)
                target.flush()
                offset+=len(raw)
                print('B9_CONV_BYTES',offset,flush=True)
            if time.perf_counter()-before>165:
                raise TimeoutError('Bounded download; partial preserved')
    assert path.stat().st_size==151335834
    report.update(status='downloaded',sha256=hashlib.sha256(path.read_bytes()).hexdigest())
except Exception as exc:
    report['error']=repr(exc)
report.update(elapsed_s=time.perf_counter()-before,
              bytes=path.stat().st_size if path.exists() else 0)
(BASE/'conv_download_result.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
