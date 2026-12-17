set -eu
timeout 20 python3 -u - <<'PY'
import hashlib,json,pathlib,tarfile
base=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
archive=base/'results_v1.tar.gz'
with tarfile.open(archive,'w:gz') as handle:
 for name in ['bbox40','seg40','bbox40_r2','seg40_r2']:
  root=base/name
  if root.exists():
   for path in root.rglob('*'):
    if path.is_file() and path.suffix in {'.json','.jsonl','.csv','.yaml','.txt'}:
     handle.add(path,arcname=path.relative_to(base).as_posix())
  log=base/(name+'.log')
  if log.exists():handle.add(log,arcname=log.name)
  launch=base/(name+'_launch.json')
  if launch.exists():handle.add(launch,arcname=launch.name)
 for path in [base/'partglee_download.json',base/'part_train.py']:
  if path.exists():handle.add(path,arcname=path.name)
report={'archive':archive.name,'bytes':archive.stat().st_size,
 'sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
(base/'results_v1.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
PY
