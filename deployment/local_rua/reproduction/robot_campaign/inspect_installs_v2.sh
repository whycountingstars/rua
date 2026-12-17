set -u
date --iso-8601=seconds
python3 - <<'PY'
import json,pathlib,subprocess,os
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
for name in ['offline_install_v2','supplements','runtime207','build_runtime_v2','toppra_v2']:
 p=r/(name+'.exit')
 log=r/'logs'/(name+'.log')
 print(json.dumps({'stage':name,'exit':p.read_text().strip() if p.is_file() else None,'tail':log.read_text()[-1000:] if log.is_file() else None}))
for name in ['install_torch_runtime.log','build_curobo.log','build_clip.log','build_toppra_v2.log']:
 p=r/'logs'/name
 if p.is_file(): print(name,p.read_text()[-1600:])
out=subprocess.check_output(['ps','-u',str(os.getuid()),'-o','pid,ppid,etime,pcpu,stat,args'],text=True)
for row in out.splitlines():
 if any(name in row for name in ['install_offline_v2.py','install_supplement.py','build_runtime.py','pip wheel','pip install','cc1plus','nvcc']): print(row[:230])
PY
