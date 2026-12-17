set -eu
. /usr/local/bin/SCI_NET on >/dev/null
timeout 30 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u - <<'PY'
import json,pathlib,subprocess,urllib.request
root=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
for path in root.glob('*'):
 if path.is_file():print(json.dumps({'file':path.name,'bytes':path.stat().st_size}),flush=True)
for url in ['https://s3.amazonaws.com/images.cocodataset.org/train2017/000000149115.jpg',
 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11s.pt']:
 try:
  with urllib.request.urlopen(url,timeout=10) as response:
   data=response.read()
  if url.endswith('yolo11s.pt'):
   import hashlib
   digest=hashlib.sha256(data).hexdigest()
   assert digest=='85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5'
   (root/'yolo11s_net.pt').write_bytes(data)
  print(json.dumps({'url':url,'bytes':len(data),'status':'downloaded'}),flush=True)
 except Exception as exc:print(json.dumps({'url':url,'error':str(exc)}),flush=True)
PY
