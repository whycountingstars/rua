set -u
. /usr/local/bin/SCI_NET use us2 >/dev/null
python3 - <<'PY'
import json, os, urllib.parse, urllib.request
for key,value in os.environ.items():
    if 'proxy' in key.lower():
        parsed=urllib.parse.urlparse(value)
        print(json.dumps(dict(name=key,scheme=parsed.scheme,host=parsed.hostname,port=parsed.port)))
for url in ['https://pypi.org/simple/numpy/','http://mirrors.aliyun.com/pypi/simple/numpy/']:
    try:
        with urllib.request.urlopen(url,timeout=8) as r:
            print(json.dumps(dict(url=url,status=r.status)))
    except Exception as e:
        print(json.dumps(dict(url=url,error=repr(e))))
PY
for python_bin in /mnt/conda/wangxiaoyu/rua/env/bin/python /mnt/conda/wangxiaoyu/rua/coder-env/bin/python; do
  "$python_bin" - <<'PY'
import importlib.util,json,sys
names=['torch','sapien','mplib','open3d','scipy','cv2','trimesh','yaml','numpy']
print(json.dumps(dict(python=sys.version,available={n:importlib.util.find_spec(n) is not None for n in names})))
PY
done
