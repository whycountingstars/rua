set -eu
timeout 50 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u - <<'PY'
import hashlib,json,pathlib,subprocess,tarfile,time
base=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
cache=pathlib.Path('/mnt/conda/wangxiaoyu/rua/part_a_20261209/cached')
cache.mkdir(parents=True,exist_ok=True)
def read_retry(path):
 for attempt in range(4):
  try:return path.read_bytes()
  except OSError as exc:
   print(json.dumps({'read_retry':str(path),'attempt':attempt,'error':str(exc)}),flush=True)
   if attempt==3:raise
   time.sleep(.5)
for source,name,expected in [
 (base/'yolo11s.pt','yolo11s.pt','85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5'),
 (pathlib.Path('/home/wangxiaoyu/rua/reliability_a/yolo11s-seg.pt'),'yolo11s-seg.pt',None),
 (base/'paco_parts.tar.gz','paco_parts.tar.gz','9cb674707e8d265651f96ecfce18b36761af1d28cbc060882f0673d07109590c'),
 (base/'seg_labels.tar.gz','seg_labels.tar.gz','b702616c11157149a98ff07fbcd599badde78b9896473f478209734a5437a290'),
 (base/'part_train.py','part_train.py','d5469cb3456329784c0a5ddb6e216daccd3adabe7109ae5483351d5b734f8c6d')]:
 raw=read_retry(source)
 digest=hashlib.sha256(raw).hexdigest()
 if expected:assert digest==expected,(name,digest)
 target=cache/name
 target.write_bytes(raw)
 assert hashlib.sha256(read_retry(target)).hexdigest()==digest
 print(json.dumps({'cached':name,'sha256':digest,'bytes':len(raw)}),flush=True)
for dataset,archive in [('data_bbox','paco_parts.tar.gz')]:
 root=cache/dataset
 root.mkdir(exist_ok=False)
 with tarfile.open(cache/archive) as handle:
  for member in handle.getmembers():
   assert member.isfile() and (root/member.name).resolve().is_relative_to(root)
  handle.extractall(root,filter='data')
root=cache/'data_seg'
root.mkdir(exist_ok=False)
for path in (cache/'data_bbox').iterdir():
 if path.name!='labels':(root/path.name).symlink_to(path)
with tarfile.open(cache/'seg_labels.tar.gz') as handle:
 for member in handle.getmembers():
  assert member.isfile() and (root/member.name).resolve().is_relative_to(root)
 handle.extractall(root,filter='data')
print('PART_CACHED_READY',flush=True)
PY
