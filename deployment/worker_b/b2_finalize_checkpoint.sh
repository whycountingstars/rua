set -eu
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import hashlib,json,shutil,time,fcntl
from pathlib import Path
root=Path('/home/wangxiaoyu/rua')
manifest=json.loads((root/'worker_b2/base_metadata/manifest.json').read_text())
dest=root/'checkpoints/B2_qwen35_4b'
report=dict(repo=manifest['repo'],revision=manifest['revision'],files=[])
with Path('/mnt/conda/wangxiaoyu/rua/cache/B2_qwen35_parts/download.lock').open('w') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 for item in manifest['files']:
  p=dest/item['name']
  if not item['name'].endswith('.safetensors'):
   source=root/'checkpoints/coder4b'/item['name']
   if item['name']=='model.safetensors.index.json':source=root/'worker_b2/base_metadata'/item['name']
   raw=source.read_bytes()
   if item['sha256']:assert hashlib.sha256(raw).hexdigest()==item['sha256']
   else:assert hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==item['git_sha1']
   if p.exists() and p.read_bytes()!=raw:
    p.rename(p.with_suffix(p.suffix+'.partial_preserved'))
   p.write_bytes(raw)
  assert p.stat().st_size==item['size'],p.name
  h=hashlib.sha256()
  with p.open('rb') as src:
   while block:=src.read(8*1024*1024):h.update(block)
  if item['sha256']:assert h.hexdigest()==item['sha256'],p.name
  report['files'].append(dict(name=p.name,size=p.stat().st_size,sha256=h.hexdigest()))
  print('WHOLE_FILE_VERIFIED',p.name,flush=True)
 report['verified_at_unix_s']=time.time()
 out=root/'logs/B2_download_20261203_final'
 out.mkdir(exist_ok=False)
 (out/'complete.json').write_text(json.dumps(report,indent=2))
 print('B2_BASE_CHECKPOINT_COMPLETE',flush=True)
PY
