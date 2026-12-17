import concurrent.futures
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT.parent / "远程算力"))

from remote_207 import node_connection  # noqa: E402

REMOTE = """
import json,pathlib,subprocess,socket
r={}
for key,args in {
 'gpus':['nvidia-smi','--query-gpu=index,pci.bus_id,name,memory.used,memory.total,utilization.gpu','--format=csv'],
 'processes':['nvidia-smi','--query-compute-apps=pid,gpu_uuid,process_name,used_gpu_memory','--format=csv'],
 'sessions':['tmux','list-sessions','-F','#{session_name}'],
}.items():
 p=subprocess.run(args,capture_output=True,text=True,timeout=12)
 r[key]={'exit':p.returncode,'output':p.stdout,'error':p.stderr}
r['ports']={}
for port in [18105,18927,18929,18847,18848]:
 s=socket.socket();s.settimeout(.4)
 r['ports'][port]=s.connect_ex(('127.0.0.1',port))==0;s.close()
r['paths']={p:pathlib.Path(p).exists() for p in [
 '/home/wangxiaoyu/rua/checkpoints/coder4b',
 '/home/wangxiaoyu/rua/checkpoints/pi05_libero_130',
 '/mnt/conda/wangxiaoyu/rua/env/bin/python',
 '/mnt/conda/wangxiaoyu/rua/coder-env/bin/python',
 '/home/wangxiaoyu/rua/reliability_a/A_reliability_20261203_r2/inference.pt']}
print(json.dumps(r))
"""


def probe_node(name):
    try:
        with node_connection(name) as node:
            stdin, stdout, stderr = node.exec_command("timeout 55 python3 -u -", timeout=60)
            stdin.write(REMOTE)
            stdin.channel.shutdown_write()
            raw = stdout.read().decode()
            error = stderr.read().decode()
            code = stdout.channel.recv_exit_status()
            return name, {"exit": code, "result": json.loads(raw) if raw else None,
                          "error": error[-500:]}
    except Exception as exc:
        return name, {"error": type(exc).__name__}


def main():
    out = ROOT / "runs/A_online_resources_20261209"
    out.mkdir(exist_ok=True)
    cfg = json.loads((ROOT / "deployment/config.json").read_text())
    report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "planner_credential_available": bool(os.environ.get(cfg["planner"]["api_key_env"])),
              "packages": {n: importlib.util.find_spec(n) is not None
                           for n in ["torch", "onnxruntime", "robosuite", "requests", "openai"]}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        for node, result in executor.map(probe_node, ["200", "204", "207"]):
            report[node] = result
            print(json.dumps({node: result}), flush=True)
    (out / "resources.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"local": {k: v for k, v in report.items() if not k.isdigit()}}))


if __name__ == "__main__":
    main()
