set -eu
timeout 20 python3 -u - <<'PY'
import hashlib,json,pathlib,tarfile
base=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209/official')
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
with tarfile.open(base/'official_results.tar.gz','w:gz') as archive:
 for path in base.glob('*'):
  if path.is_file() and path.suffix in {'.json','.log','.sh','.py'}:
   archive.add(path,arcname=path.name)
  elif path.is_dir() and (path/'summary.json').exists():
   archive.add(path,arcname=path.name)
 for name in ['downloads.json','setup.log','build.log','paco_detectron.log','partglee_adaptations.json']:
  path=root/name
  if path.exists():archive.add(path,arcname='environment/'+name)
path=base/'official_results.tar.gz'
print(json.dumps({'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}),flush=True)
PY
