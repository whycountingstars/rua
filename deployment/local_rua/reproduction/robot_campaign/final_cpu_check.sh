set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_VISIBLE_DEVICES=''
"$RC_ENV/env/bin/python" - <<'PY'
import json,pathlib,subprocess,sys,importlib.metadata as m
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
results={}
for name in ['numpy','scipy','cv2','sapien','mplib','open3d','toppra','yourdfpy','openai','torch','clip','curobo']:
 p=subprocess.run([sys.executable,'-c',f'import {name}; print({name}.__file__)'],text=True,capture_output=True,timeout=90)
 results[name]=dict(returncode=p.returncode,stdout=p.stdout,stderr=p.stderr)
p=subprocess.run([sys.executable,'-m','pip','check'],text=True,capture_output=True,timeout=60)
report=dict(imports=results,pip_check=dict(returncode=p.returncode,stdout=p.stdout,stderr=p.stderr),versions={d.metadata['Name']:d.version for d in m.distributions()},motiongen_cpu_import_not_expected=True,robot_outcomes_read_from_official_ledger=True)
(r/'final_cpu_environment.json').write_text(json.dumps(report,indent=2))
print(json.dumps(dict(imports={n:v['returncode'] for n,v in results.items()},pip_check=report['pip_check'])),flush=True)
PY
