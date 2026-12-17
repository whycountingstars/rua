set -eu
timeout 20 python3 -u - <<'PY'
import datetime,json,subprocess
print(datetime.datetime.now(datetime.timezone.utc).isoformat())
for command in [
    ['tmux','list-sessions'],
    ['nvidia-smi','--query-gpu=uuid,memory.used,utilization.gpu','--format=csv'],
    ['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory','--format=csv']
]:
    result=subprocess.run(command,capture_output=True,text=True,timeout=5)
    print(json.dumps({'command':command,'exit_code':result.returncode,
                      'stdout':result.stdout,'stderr':result.stderr}),flush=True)
PY
