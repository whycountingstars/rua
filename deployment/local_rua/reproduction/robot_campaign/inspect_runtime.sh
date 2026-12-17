set -u
date --iso-8601=seconds
python3 - <<'PY'
import json,pathlib,re
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
for name in ['f_actual_v2','r_actual','toppra_v2']:
 p=r/(name+'.exit'); log=r/'logs'/(name+'.log')
 print(json.dumps({'stage':name,'exit':p.read_text().strip() if p.is_file() else None,'tail':log.read_text()[-1400:] if log.is_file() else None}))
p=r/'logs/build_curobo.log'
if p.is_file():
 t=p.read_text(); print(json.dumps({'curobo_extensions_started':re.findall("building '(.*?)' extension",t),'tail':t[-1800:]}))
for name in ['build_toppra_v2.log','build_clip.log']:
 p=r/'logs'/name
 if p.is_file(): print(name,p.read_text()[-1200:])
for branch in ['F_pilot','R_pilot']:
 d=r/branch/'campaign/results'
 for p in d.glob('*.jsonl'):
  print(branch,p.name,p.read_text()[-4000:])
PY
