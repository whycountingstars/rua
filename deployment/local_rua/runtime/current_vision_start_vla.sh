set -eu
ROOT=/home/wangxiaoyu/rua
JOB=$ROOT/current_vision_sim_20261209_v1
mkdir -p "$JOB"
if tmux has-session -t rua-current-vision-vla 2>/dev/null; then echo ALREADY_RUNNING; exit 0; fi
python3 - <<'PY'
import pathlib,subprocess,json,shlex
root=pathlib.Path('/home/wangxiaoyu/rua');job=root/'current_vision_sim_20261209_v1'
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used,memory.total','--format=csv,noheader,nounits'],text=True)
free=[line.split(',')[0].strip() for line in rows.splitlines() if int(line.split(',')[1])<128 and int(line.split(',')[2])>=11000]
assert free,'NO_FREE_GPU'
gpu=free[0]
source=(root/'serve_remote.py').read_text()
source=source.replace('os.environ["CUDA_VISIBLE_DEVICES"] = available[0]','os.environ["CUDA_VISIBLE_DEVICES"] = '+repr(gpu))
source=source.replace('    os.environ["OMP_NUM_THREADS"] = "4"','    import torch\n    reservation = torch.zeros(1, device="cuda")\n    print("CUDA_RESERVED", torch.cuda.get_device_properties(0), flush=True)\n    os.environ["OMP_NUM_THREADS"] = "4"')
source=source.replace('"cuda_visible_devices": available[0]','"cuda_visible_devices": '+repr(gpu))
source=source.replace('ROOT / "logs/inference_smoke.json"','ROOT / "current_vision_sim_20261209_v1/inference_smoke.json"')
source=source.replace('port=18105','port=18927')
if (job/'service.log').exists():
 import time
 (job/('service_failed_'+str(time.time_ns())+'.log')).write_bytes((job/'service.log').read_bytes())
(job/'serve.py').write_text(source)
(job/'binding.json').write_text(json.dumps({'gpu_uuid':gpu,'free_snapshot':rows},indent=2))
command=['env','CUDA_VISIBLE_DEVICES='+gpu,'CUDA_DEVICE_ORDER=PCI_BUS_ID','OMP_NUM_THREADS=4','HF_HUB_OFFLINE=1','timeout','--kill-after=20s','3600','/mnt/conda/wangxiaoyu/rua/env/bin/python','-u',str(job/'serve.py')]
shell=shlex.join(command)+' > '+shlex.quote(str(job/'service.log'))+' 2>&1'
subprocess.run(['tmux','new-session','-d','-s','rua-current-vision-vla',shell],check=True)
print('STARTED',gpu)
PY
