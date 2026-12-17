set -eu
python3 - <<'PY'
import pathlib,os,signal,time,subprocess
target='/home/wangxiaoyu/rua/current_vision_sim_20261209_v1/serve.py'
owned=[]
for path in pathlib.Path('/proc').iterdir():
 if not path.name.isdigit():continue
 try:args=(path/'cmdline').read_bytes().split(b'\0')
 except (OSError,ProcessLookupError):continue
 if target.encode() in args and pathlib.Path(args[0].decode()).name=='python':
  owned.append(int(path.name))
for pid in owned:
 print('TERM_OWN_VLA',pid);os.kill(pid,signal.SIGTERM)
time.sleep(3)
for pid in owned:
 proc=pathlib.Path('/proc')/str(pid)
 if proc.exists() and target.encode() in (proc/'cmdline').read_bytes().split(b'\0'):
  print('KILL_OWN_VLA',pid);os.kill(pid,signal.SIGKILL)
time.sleep(1)
subprocess.run(['tmux','has-session','-t','rua-current-vision-vla'])
print('OWN_SERVERS_REMAIN',[p.name for p in pathlib.Path('/proc').iterdir()
 if p.name.isdigit() and (p/'cmdline').exists()
 and target.encode()+b'\0' in (p/'cmdline').read_bytes()
 and b'python\0' in (p/'cmdline').read_bytes()])
PY
date -u
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv
nvidia-smi --query-gpu=index,uuid,memory.used --format=csv
