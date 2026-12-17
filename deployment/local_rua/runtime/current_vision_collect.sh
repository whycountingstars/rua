set -eu
python3 - <<'PY'
import pathlib,json,base64,hashlib,subprocess
root=pathlib.Path('/home/wangxiaoyu/rua/current_vision_sim_20261209_v1')
records={}
for path in root.iterdir():
 if path.is_file() and path.stat().st_size<200000:
  raw=path.read_bytes()
  records[path.name]={'sha256':hashlib.sha256(raw).hexdigest(),
                      'bytes':len(raw),'base64':base64.b64encode(raw).decode()}
print(json.dumps({'files':records,'time_utc':subprocess.check_output(['date','-u'],text=True)}))
PY
