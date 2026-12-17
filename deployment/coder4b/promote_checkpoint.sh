set -eu
python3 -u - <<'PY'
import hashlib,json,time
from pathlib import Path
root=Path('/home/wangxiaoyu/rua')
dest=root/'checkpoints/coder4b'
manifest=json.loads((root/'manifest.json').read_text())
report={'repo':manifest['repo'],'revision':manifest['revision'],'files':[]}
for item in manifest['files']:
 p=dest/item['name']
 if not p.exists() and item['name']=='model.safetensors':
  p=dest/'model.safetensors.assembling'
 assert p.stat().st_size==item['size'],item['name']
 algorithm='sha256' if item['sha256'] else 'sha1'
 h=hashlib.new(algorithm); full=hashlib.sha256()
 if algorithm=='sha1': h.update(f"blob {item['size']}\0".encode())
 with p.open('rb') as f:
  while data:=f.read(8*1024*1024):
   h.update(data); full.update(data)
 assert h.hexdigest()==(item['sha256'] or item['git_sha1']),item['name']
 if p.name.endswith('.assembling'):
  target=dest/item['name']; p.replace(target); p=target
 report['files'].append({'name':item['name'],'size':item['size'],'sha256':full.hexdigest()})
 print('VERIFIED',item['name'],flush=True)
report['verified_at_unix_s']=time.time()
(root/'logs/coder_download_complete.json').write_text(json.dumps(report,indent=2))
print('CODER_CHECKPOINT_COMPLETE',flush=True)
PY
