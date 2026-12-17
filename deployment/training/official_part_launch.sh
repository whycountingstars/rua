set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
PART_BASE=/home/wangxiaoyu/rua/part_a_20261209/official
env PART_ROOT="$PART_ROOT" PART_BASE="$PART_BASE" python3 -u - <<'PY'
import json,os,pathlib,shlex,subprocess,tarfile
root=pathlib.Path(os.environ['PART_ROOT'])
base=pathlib.Path(os.environ['PART_BASE'])
data=root/'new_eval'
if not data.exists():
 data.mkdir()
 with tarfile.open(base/'new_eval_inputs.tar.gz') as archive:
  for member in archive.getmembers():
   assert (data/member.name).resolve().is_relative_to(data)
  archive.extractall(data)
code=next((root/'paco_detectron').iterdir())
paco=next((root/'paco').iterdir())
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True,timeout=10)
processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader'],text=True,timeout=10)
free=[line.split(',')[0].strip() for line in rows.splitlines() if int(line.split(',')[1])<128 and line.split(',')[0].strip() not in processes]
assert free,(rows,processes)
gpu=free[0]
out=base/'paco_parents83_v1'
assert not out.exists()
paths=[str(code),str(paco),str(root/'deps'),'/home/wangxiaoyu/rua/reliability_a/deps','/mnt/conda/wangxiaoyu/rua/coder-env/lib/python3.11/site-packages','/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages']
command=['env',f'CUDA_VISIBLE_DEVICES={gpu}','PYTHONPATH='+':'.join(paths),'OMP_NUM_THREADS=4','TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1','timeout','--kill-after=20','1200',str(root/'env/bin/python'),'-u',str(base/'official_part_infer.py'),'--code',str(paco),'--weights',str(root/'paco_r50.pth'),'--data',str(data),'--inputs',str(data/'inputs.jsonl'),'--out',str(out)]
script=base/'paco_run.sh'
script.write_text('set -eu\n'+shlex.join(command)+'\n')
(base/'paco_launch.json').write_text(json.dumps({'gpu':gpu,'command':command,'resource_snapshot':{'gpus':rows,'processes':processes}},indent=2))
subprocess.run(['tmux','new-session','-d','-s','rua-official-paco83','bash '+shlex.quote(str(script))+' > '+shlex.quote(str(base/(out.name+'_run.log')))+' 2>&1'],check=True)
print(json.dumps({'session':'rua-official-paco83','gpu':gpu,'out':str(out)}),flush=True)
PY
