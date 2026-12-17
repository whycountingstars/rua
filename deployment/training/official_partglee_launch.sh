set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
PART_BASE=/home/wangxiaoyu/rua/part_a_20261209/official
env PART_ROOT="$PART_ROOT" PART_BASE="$PART_BASE" python3 -u - <<'PY'
import json,os,pathlib,shlex,subprocess
root=pathlib.Path(os.environ['PART_ROOT'])
base=pathlib.Path(os.environ['PART_BASE'])
code=next((root/'partglee').iterdir())
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True,timeout=10)
processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader'],text=True,timeout=10)
free=[line.split(',')[0].strip() for line in rows.splitlines() if int(line.split(',')[1])<128 and line.split(',')[0].strip() not in processes]
assert free,(rows,processes)
gpu=free[0]
out=base/'partglee_mirror83_v2'
assert not out.exists()
paths=[str(code),str(root/'deps'),'/home/wangxiaoyu/rua/reliability_a/deps','/mnt/conda/wangxiaoyu/rua/coder-env/lib/python3.11/site-packages','/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages']
command=['env',f'CUDA_VISIBLE_DEVICES={gpu}','PYTHONPATH='+':'.join(paths),'OMP_NUM_THREADS=4','TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1','HF_HUB_OFFLINE=1','timeout','--kill-after=20','1200',str(root/'env/bin/python'),'-u',str(base/'official_part_infer.py'),'--model','partglee','--code',str(code),'--weights',str(root/'PartGLEE_RN50.pth'),'--data',str(root/'new_eval'),'--inputs',str(root/'new_eval/inputs.jsonl'),'--out',str(out)]
command.append('--mirror-ensemble')
script=base/'partglee_run.sh'
script.write_text('set -eu\n'+shlex.join(command)+'\n')
(base/'partglee_launch.json').write_text(json.dumps({'gpu':gpu,'command':command,'resource_snapshot':{'gpus':rows,'processes':processes}},indent=2))
subprocess.run(['tmux','new-session','-d','-s','rua-official-partglee83','bash '+shlex.quote(str(script))+' > '+shlex.quote(str(base/(out.name+'_run.log')))+' 2>&1'],check=True)
print(json.dumps({'session':'rua-official-partglee83','gpu':gpu,'out':str(out)}),flush=True)
PY
