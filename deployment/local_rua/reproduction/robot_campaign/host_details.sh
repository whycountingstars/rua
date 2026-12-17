python3 - <<'PY'
import json,pathlib,subprocess,sys,urllib.request,shutil
result={'system_python':sys.version,'python_bins':{name:shutil.which(name) for name in ['python3.10','python3.11','uv','curl','git']}}
for root in ['/opt','/mnt/conda','/usr/share/vulkan/icd.d','/usr/lib/x86_64-linux-gnu']:
 p=pathlib.Path(root)
 result[root]=[str(v) for v in p.glob('*') if root!='/usr/lib/x86_64-linux-gnu' or 'vulkan' in v.name or 'nvidia' in v.name]
for url in ['https://pypi.org/pypi/uv/json','https://huggingface.co/api/datasets/TianxingChen/RoboTwin2.0/tree/main?recursive=false&expand=true']:
 try:
  with urllib.request.urlopen(url,timeout=20) as r: data=json.load(r)
  result[url]=[{'path':v['path'],'size':v['size'],'lfs':v.get('lfs')} for v in data if v['path'] in ['objects.zip','embodiments.zip','background_texture.zip']] if isinstance(data,list) else {'version':data['info']['version']}
 except Exception as e: result[url]=type(e).__name__+':'+str(e)
print(json.dumps(result,indent=2))
PY
