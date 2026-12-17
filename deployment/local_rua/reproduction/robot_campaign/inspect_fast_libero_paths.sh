set -u
python3 - <<'PY'
import importlib.metadata,json,pathlib,subprocess
roots=['/home/wangxiaoyu/rua/worker_b8','/mnt/conda/wangxiaoyu/rua/B8_sim','/mnt/conda/wangxiaoyu/rua/env','/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_official_source']
for name in roots:
 p=pathlib.Path(name)
 print('root',name,'exists',p.exists(),'children',[x.name for x in p.iterdir()][:30] if p.is_dir() else [])
for name in ['/home/wangxiaoyu/rua/worker_b8/sim_deps','/mnt/conda/wangxiaoyu/rua/B8_sim/deps']:
 p=pathlib.Path(name)
 if p.exists():print('metadata',name,[(d.metadata.get('Name'),d.version) for d in importlib.metadata.distributions(path=[name])])
p=pathlib.Path('/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO')
print('LIBERO_git',subprocess.run(['git','-C',str(p),'rev-parse','HEAD'],capture_output=True,text=True).stdout.strip())
for p in pathlib.Path('/home/wangxiaoyu/rua/worker_b8').glob('**/config.yaml'):
 if len(p.relative_to('/home/wangxiaoyu/rua/worker_b8').parts)<6:print('config',str(p),p.read_text()[:1800])
PY
