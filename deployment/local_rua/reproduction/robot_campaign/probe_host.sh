python3 - <<'PY'
import json, os, pathlib, shutil, subprocess, time
def run(command):
    try:
        p=subprocess.run(command,capture_output=True,text=True,timeout=20)
        return dict(code=p.returncode,stdout=p.stdout,stderr=p.stderr)
    except Exception as e:
        return dict(error=type(e).__name__)
roots=['/home/wangxiaoyu','/home/wangxiaoyu/rua','/mnt/conda/wangxiaoyu','/mnt/conda/wangxiaoyu/rua','/usr/local']
inventory={}
for root in roots:
    try:
        inventory[root]=[dict(name=p.name,directory=p.is_dir()) for p in pathlib.Path(root).iterdir() if not p.name.startswith('.')]
    except OSError as e:
        inventory[root]=type(e).__name__
print(json.dumps(dict(unix_time=time.time(),host=run(['hostname']),identity=run(['id']),
    gpu=run(['nvidia-smi','--query-gpu=index,uuid,name,driver_version,memory.total,memory.used,utilization.gpu','--format=csv,noheader']),
    processes=run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory','--format=csv,noheader']),
    disk=run(['df','-h','/home/wangxiaoyu','/mnt/conda/wangxiaoyu']),
    commands={k:shutil.which(k) for k in ['python3','nvcc','conda','tmux','ffmpeg','ninja','cmake']},
    nvcc=run(['nvcc','--version']) if shutil.which('nvcc') else None,
    os=run(['uname','-a']),inventory=inventory),ensure_ascii=False,indent=2))
PY
