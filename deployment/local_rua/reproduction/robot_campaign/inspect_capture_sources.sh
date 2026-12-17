python3 - <<'PY'
import hashlib,json,pathlib,tarfile
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
a=r/'robotwin-official-6dde571.tar.gz'
rows=[]
with tarfile.open(a) as tar:
 for member in tar:
  name=pathlib.PurePosixPath(member.name).name.lower()
  if member.isfile() and name in {'camera.py','cameras.py','_base_task.py','base_task.py'}:
   data=tar.extractfile(member).read()
   rows.append({'path':member.name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'source':data.decode('utf-8')})
if not rows:raise ValueError('no_capture_source_found')
print(json.dumps({'archive':str(a),'files':rows}))
PY
