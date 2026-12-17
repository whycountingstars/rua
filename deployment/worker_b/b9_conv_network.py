import json
import os
import subprocess
import time
import urllib.request

url=('https://github.com/Dao-AILab/causal-conv1d/releases/download/v1.5.4/'
     'causal_conv1d-1.5.4%2Bcu12torch2.7cxx11abiTRUE-cp311-cp311-linux_x86_64.whl')
for proxy in [False,True]:
    if proxy:
        probe=subprocess.run(['bash','-c',
                              '. /usr/local/bin/SCI_NET on >/dev/null; env'],
                             capture_output=True,text=True,timeout=10)
        for line in probe.stdout.splitlines():
            key,_,value=line.partition('=')
            if key.lower() in ['http_proxy','https_proxy','all_proxy','no_proxy']:
                os.environ[key]=value
        urllib.request.install_opener(urllib.request.build_opener())
    before=time.perf_counter()
    try:
        request=urllib.request.Request(url,headers={'Range':'bytes=0-1023'})
        with urllib.request.urlopen(request,timeout=20) as response:
            raw=response.read(1024)
            print(json.dumps(dict(proxy=proxy,status=response.status,bytes_read=len(raw),
                                  zip_signature=raw[:4]==b'PK\x03\x04',
                                  content_length=response.headers.get('Content-Length'),
                                  elapsed_s=time.perf_counter()-before)),flush=True)
    except Exception as exc:
        print(json.dumps(dict(proxy=proxy,error=repr(exc),
                              elapsed_s=time.perf_counter()-before)),flush=True)
