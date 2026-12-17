set -eu
python3 - <<'PY'
import pathlib,json,hashlib,base64,os,signal,time,subprocess
root=pathlib.Path('/home/wangxiaoyu/rua/task_fit_20261209_v1')
result={}
for path in root.iterdir():
 if path.is_file() and path.stat().st_size<2000000:
  raw=path.read_bytes()
  result[path.name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                     'base64':base64.b64encode(raw).decode()}
print(json.dumps({'files':result}),flush=True)
target=str(root/'serve.py').encode()
owned=[]
for path in pathlib.Path('/proc').iterdir():
 if not path.name.isdigit():continue
 try:args=(path/'cmdline').read_bytes().split(b'\0')
 except (OSError,ProcessLookupError):continue
 if target in args and pathlib.Path(args[0].decode()).name=='python':
  owned.append(int(path.name))
for pid in owned:
 print('TERM_OWN_VLA',pid);os.kill(pid,signal.SIGTERM)
time.sleep(3)
for pid in owned:
 proc=pathlib.Path('/proc')/str(pid)
 if proc.exists() and target in (proc/'cmdline').read_bytes().split(b'\0'):
  print('KILL_OWN_VLA',pid);os.kill(pid,signal.SIGKILL)
time.sleep(1)
subprocess.run(['tmux','has-session','-t','rua-task-fit-vla'])
print('OWN_SERVERS_REMAIN',[pid for pid in owned if (pathlib.Path('/proc')/str(pid)).exists()])
PY
date -u
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv
nvidia-smi --query-gpu=index,uuid,memory.used --format=csv
