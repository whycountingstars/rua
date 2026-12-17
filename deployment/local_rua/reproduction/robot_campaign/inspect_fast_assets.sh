python3 - <<'PY'
import pathlib,json,os
root=pathlib.Path('/home/wangxiaoyu/rua')
out={}
for pattern in ['**/wooden_cabinet.xml','**/LIBERO-PRO-assets*','**/libero_pro_assets*']:
 rows=[]
 for p in root.glob(pattern):
  rows.append({'path':str(p),'bytes':p.stat().st_size,'is_file':p.is_file()})
  if len(rows)>30:break
 out[pattern]=rows
p=root/'worker_b8/LIBERO-PRO/liberopro/liberopro/assets'
out['asset_top']=[{'name':x.name,'is_dir':x.is_dir(),'is_symlink':x.is_symlink()} for x in p.iterdir()]
print(json.dumps(out))
PY
