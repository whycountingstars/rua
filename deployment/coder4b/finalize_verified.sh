set -eu
python3 - <<'PY'
import fcntl,hashlib,json,time
from pathlib import Path
root=Path('/home/wangxiaoyu/rua')
dest=root/'checkpoints/coder4b'
manifest=json.loads((root/'manifest.json').read_text())
observed='400f08536d9a24b959713c7e2f680e5619033965845f0b41fa08ee4a7cc84124'
with Path('/mnt/conda/wangxiaoyu/rua/cache/coder4b_download.lock').open('w') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 main=next(x for x in manifest['files'] if x['name']=='model.safetensors')
 assert observed==main['sha256']
 pending=dest/'model.safetensors.assembling'
 if pending.exists():
  assert pending.stat().st_size==main['size']
  pending.replace(dest/main['name'])
 from importlib.util import spec_from_file_location,module_from_spec
 spec=spec_from_file_location('download_coder',root/'download_coder.py')
 module=module_from_spec(spec); spec.loader.exec_module(module)
 report=dict(repo=manifest['repo'],revision=manifest['revision'],files=[],
             main_verification=dict(method='full SHA256 read on node 204 after transient EIO',
                                    sha256=observed,bytes=main['size'],elapsed_s=126.62522439891472),
             finalized_at_unix_s=time.time())
 for item in manifest['files']:
  path=dest/item['name']
  if item['name']=='model.safetensors':
   assert path.stat().st_size==item['size']
   sha=observed
  else:
   assert module.valid(path,item),item['name']
   sha=module.digest(path,'sha256')
  report['files'].append(dict(name=item['name'],size=path.stat().st_size,sha256=sha))
 (root/'logs/coder_download_complete.json').write_text(json.dumps(report,indent=2))
 print('FULL_CHECKPOINT_VERIFIED',len(report['files']),observed,flush=True)
PY
