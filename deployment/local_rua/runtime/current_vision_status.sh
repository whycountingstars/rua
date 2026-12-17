set -eu
date -u
tmux list-sessions || true
tail -c 7000 /home/wangxiaoyu/rua/current_vision_sim_20261209_v1/service.log
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_gpu_memory --format=csv
nvidia-smi --query-gpu=index,uuid,pci.bus_id,memory.used,memory.total --format=csv
ps -eo pid,ppid,etimes,pcpu,rss,stat,comm | awk '$2==723715 || $1==723716 || $9=="python"'
python3 - <<'PY'
import pathlib,subprocess,json,socket
print('HOST',socket.gethostname())
panes=subprocess.check_output(['tmux','list-panes','-t','rua-current-vision-vla','-F','#{pane_pid}'],text=True)
print('PANES',panes)
allrows=subprocess.check_output(['ps','-eo','pid,ppid,etimes,pcpu,rss,stat,comm'],text=True).splitlines()
print('\n'.join(r for r in allrows if 'python' in r or 'timeout' in r))
for row in allrows:
 if 'python' not in row:continue
 pid=row.split()[0];proc=pathlib.Path('/proc')/pid
 try:
  cmd=(proc/'cmdline').read_bytes().decode().replace('\0',' ')
  if 'current_vision_sim_20261209_v1' not in cmd:continue
  print('OWN_PROCESS',pid,cmd)
  print('IO',(proc/'io').read_text())
  print('WAIT',(proc/'wchan').read_text())
  print('GPU_ENV',[v.decode() for v in (proc/'environ').read_bytes().split(b'\0') if v.startswith(b'CUDA_')])
 except (OSError,UnicodeError) as e:print(type(e).__name__)
PY
