set -eu
python3 - <<'PY'
import pathlib,subprocess,json,shlex
root=pathlib.Path('/home/wangxiaoyu/rua');job=root/'task_fit_20261209_v1'
job.mkdir(exist_ok=True)
assert subprocess.run(['tmux','has-session','-t','rua-task-fit-vla'],capture_output=True).returncode!=0
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used,memory.total','--format=csv,noheader,nounits'],text=True)
free=[line.split(',')[0].strip() for line in rows.splitlines() if int(line.split(',')[1])<128 and int(line.split(',')[2])>=11000]
assert free,'NO_FREE_GPU'
gpu=free[0]
source=(root/'serve_remote.py').read_text()
source=source.replace('os.environ["CUDA_VISIBLE_DEVICES"] = available[0]','os.environ["CUDA_VISIBLE_DEVICES"] = '+repr(gpu))
source=source.replace('    os.environ["OMP_NUM_THREADS"] = "4"','    import torch\n    reservation = torch.zeros(1, device="cuda")\n    print("CUDA_RESERVED", torch.cuda.get_device_properties(0), flush=True)\n    os.environ["OMP_NUM_THREADS"] = "4"')
source=source.replace('"cuda_visible_devices": available[0]','"cuda_visible_devices": '+repr(gpu))
source=source.replace('ROOT / "logs/inference_smoke.json"','ROOT / "task_fit_20261209_v1/inference_smoke.json"')
source=source.replace('port=18105','port=18975')
needle='    started = time.monotonic()\n    facade = Pi05VLAFacade('
replacement='''    class SeededFacade(Pi05VLAFacade):
        def predict(self, obs, options=None):
            options = options or {}
            if "noise_seed" in options:
                seed = int(options["noise_seed"])
                torch.manual_seed(seed)
                torch.cuda.manual_seed_all(seed)
            torch.cuda.synchronize()
            before = time.monotonic()
            result = super().predict(obs, options)
            torch.cuda.synchronize()
            row = {"noise_seed":options.get("noise_seed"),
                   "instruction":obs["task_descriptions"],
                   "server_s":time.monotonic()-before,"shape":list(result.shape)}
            with (ROOT/"task_fit_20261209_v1/requests.jsonl").open("a") as out:
                out.write(json.dumps(row)+"\\n")
            return result
    started = time.monotonic()
    facade = SeededFacade('''
assert needle in source
source=source.replace(needle,replacement)
(job/'serve.py').write_text(source)
(job/'binding.json').write_text(json.dumps({'gpu_uuid':gpu,'free_snapshot':rows},indent=2))
command=['env','CUDA_VISIBLE_DEVICES='+gpu,'CUDA_DEVICE_ORDER=PCI_BUS_ID','OMP_NUM_THREADS=4','HF_HUB_OFFLINE=1','timeout','--kill-after=20s','3600','/mnt/conda/wangxiaoyu/rua/env/bin/python','-u',str(job/'serve.py')]
shell=shlex.join(command)+' > '+shlex.quote(str(job/'service.log'))+' 2>&1'
subprocess.run(['tmux','new-session','-d','-s','rua-task-fit-vla',shell],check=True)
print('STARTED',gpu)
PY
