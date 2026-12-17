set -eu
python3 - <<'PY'
import pathlib,json,hashlib,base64
root=pathlib.Path('/home/wangxiaoyu/rua/task_fit_20261209_v1')
result={}
for path in root.iterdir():
 if path.is_file() and path.stat().st_size<2000000:
  raw=path.read_bytes()
  result[path.name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                     'base64':base64.b64encode(raw).decode()}
print(json.dumps({'files':result}))
PY
