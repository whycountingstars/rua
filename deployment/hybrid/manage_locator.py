import argparse
import hashlib
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from reliability_remote import BASE, PYTHON, execute, node_connection  # noqa: E402

REMOTE = BASE + "/hybrid7_code"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "status", "stop"])
    parser.add_argument("--node", default="204")
    parser.add_argument("--pci", default="00000000:3D:00.0")
    parser.add_argument("--job", default="A_hybrid_20261204_locator")
    args = parser.parse_args()
    if not args.job.startswith("A_hybrid_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid job")
    out = ROOT / "runs" / args.job
    out.mkdir(exist_ok=True)
    run = BASE + "/" + args.job
    with node_connection(args.node) as node:
        if args.action == "start":
            execute(node, "mkdir -p " + REMOTE)
            paths = [
                ROOT / "deployment/hybrid/locator_service.py",
                ROOT / "deployment/perception/segmentation_locator.py",
                ROOT / "deployment/training/dense_device_guard.py",
            ]
            checks = {}
            with node.open_sftp() as sftp:
                sftp.get_channel().settimeout(30)
                for path in paths:
                    content = path.read_bytes()
                    checks[path.name] = hashlib.sha256(content).hexdigest()
                    with sftp.open(REMOTE + "/" + path.name, "wb") as handle:
                        handle.write(content)
            result = execute(
                node,
                "python3 -u -",
                f"""
import pathlib,hashlib
for name,digest in {checks!r}.items():
 assert hashlib.sha256((pathlib.Path({REMOTE!r})/name).read_bytes()).hexdigest()==digest
print('SOURCES_SHA_VERIFIED')
""",
                seconds=30,
            )
            if result["exit_code"]:
                raise ValueError("Source integrity failed")
            weights = BASE + "/A_reliability_20261203_r2/inference.pt"
            sha = "4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13"
            command = (
                f"env PYTHONPATH={REMOTE}:{BASE}/deps YOLO_CONFIG_DIR={BASE}/settings "
                "OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 "
                f"timeout --kill-after=10 3600 {PYTHON} -u {REMOTE}/dense_device_guard.py "
                f"--pci {shlex.quote(args.pci)} --out {run}_device.json "
                f"--program {REMOTE}/locator_service.py -- --weights {weights} --sha {sha} "
                f"--port 18847 --out {run} > {run}.console.log 2>&1"
            )
            script = f"""set -eu
test ! -e {run}
test ! -e {run}.console.log
tmux new-session -d -s rua-{args.job} {shlex.quote("bash -c " + shlex.quote(command))}
"""
            result = execute(node, "bash -s", script, seconds=30)
        elif args.action == "status":
            result = execute(
                node,
                "python3 -u -",
                f"""
import pathlib,subprocess,json
root=pathlib.Path({run!r})
for suffix in ['.console.log','_device.json']:
 p=pathlib.Path(str(root)+suffix)
 if p.exists(): print(p.name,p.read_text()[-3000:])
print(subprocess.run(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used','--format=csv'],capture_output=True,text=True,timeout=15).stdout)
""",
                seconds=35,
            )
        else:
            result = execute(
                node,
                "python3 -u -",
                f"""
import pathlib,os,signal,json
expected={REMOTE + "/locator_service.py"!r};job={run!r};stopped=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\\0')
 except (FileNotFoundError,PermissionError):continue
 text=[a.decode(errors='replace') for a in argv]
 if expected in text and job in text and str(os.getpid())!=p.name:
  os.kill(int(p.name),signal.SIGTERM);stopped.append(int(p.name))
print(json.dumps(dict(stopped=stopped)))
""",
                seconds=30,
            )
    (out / (args.action + ".json")).write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
