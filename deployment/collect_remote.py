"""Collect task-specific model evidence without copying credentials."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402


def main():
    target = ROOT / "deployment/records/remote_204"
    target.mkdir(parents=True, exist_ok=True)
    script = """
import importlib.metadata as m
import json,os,platform,socket,subprocess,sys
from datetime import datetime,timezone,timedelta
from pathlib import Path
report={'python':sys.version,'host':platform.node(),'versions':{}}
report['collected_at']=datetime.now(timezone(timedelta(hours=8))).isoformat()
for name in ['torch','transformers','rpent','rpent-openpi','rpent-rlinf','ray','omegaconf']:
    report['versions'][name]=m.version(name)
report['gpu_snapshot']=subprocess.check_output(['nvidia-smi','--query-gpu=index,name,memory.used,memory.total,utilization.gpu','--format=csv'],text=True)
with socket.socket() as connection:
    connection.settimeout(2)
    report['model_service_running']=connection.connect_ex(('127.0.0.1',18105))==0
report['task_model_processes']=[]
for entry in Path('/proc').iterdir():
    if not entry.name.isdigit(): continue
    try:
        argv=(entry/'cmdline').read_bytes().split(bytes([0]))
        if entry.stat().st_uid==os.getuid() and b'/home/wangxiaoyu/rua/serve_remote.py' in argv:
            report['task_model_processes'].append(int(entry.name))
    except (FileNotFoundError,ProcessLookupError): pass
Path('/home/wangxiaoyu/rua/logs/environment.json').write_text(json.dumps(report,indent=2))
"""
    with node_connection() as node:
        code = stream_command(node, "/mnt/conda/wangxiaoyu/rua/env/bin/python -", script)
        if code:
            raise SystemExit(code)
        with node.open_sftp() as sftp:
            for name in (
                "download_complete.json",
                "precision_probe.json",
                "inference_smoke.json",
                "environment.json",
                "repair.log",
                "model.log",
                "part_sample_check.json",
            ):
                source = f"/home/wangxiaoyu/rua/logs/{name}"
                sftp.get(source, str(target / name))
    print(json.dumps({"evidence_directory": str(target)}))


if __name__ == "__main__":
    main()
