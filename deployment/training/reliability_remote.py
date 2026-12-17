import argparse
import hashlib
import json
import shlex
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402

BASE = "/home/wangxiaoyu/rua/reliability_a"
PYTHON = "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python"


def execute(node, command, script=None, seconds=90):
    stdin, stdout, stderr = node.exec_command(command, timeout=seconds)
    if script:
        stdin.write(script)
    stdin.channel.shutdown_write()
    channel = stdout.channel
    end = time.monotonic() + seconds
    chunks = []
    while time.monotonic() < end:
        for ready, receive in [
            (channel.recv_ready, channel.recv),
            (channel.recv_stderr_ready, channel.recv_stderr),
        ]:
            if ready():
                chunk = receive(65536).decode(errors="replace")
                chunks.append(chunk)
                print(chunk, end="", flush=True)
        if (
            channel.exit_status_ready()
            and not channel.recv_ready()
            and not channel.recv_stderr_ready()
        ):
            return dict(exit_code=channel.recv_exit_status(), output="".join(chunks))
        time.sleep(0.05)
    channel.close()
    return dict(exit_code=None, error="local_channel_deadline", output="".join(chunks))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["probe", "sync", "setup", "stage", "status", "start", "fetch", "check"]
    )
    parser.add_argument("--node", default="207", choices=["200", "204", "207"])
    parser.add_argument("--job", default="A_reliability_20261203_r1")
    parser.add_argument("--pci")
    parser.add_argument("--sources-only", action="store_true")
    parser.add_argument("--json-only", action="store_true")
    parser.add_argument("--r2", action="store_true")
    args = parser.parse_args()
    if not args.job.startswith("A_reliability_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid job")
    local = ROOT / "runs" / (args.job + "_remote")
    local.mkdir(exist_ok=True)
    with node_connection(args.node) as node:
        if args.action == "probe":
            code = """
import importlib.util,json,subprocess
commands=[['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used,memory.total','--format=csv'],
 ['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv'],
 ['tmux','list-sessions']]
for argv in commands:
 try:
  p=subprocess.run(argv,capture_output=True,text=True,timeout=12);print(json.dumps({'command':argv,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr}),flush=True)
 except subprocess.TimeoutExpired:print(json.dumps({'command':argv,'error':'timeout'}),flush=True)
packages=['torch','torchvision','cv2','ultralytics','matplotlib','polars','psutil','scipy']
print(json.dumps({'packages':{k:importlib.util.find_spec(k) is not None
 for k in packages}}),flush=True)
"""
            result = execute(node, "timeout 55 " + PYTHON + " -u -", code, seconds=65)
        elif args.action == "sync":
            execute(node, "mkdir -p " + BASE + "/wheels " + BASE + "/settings/Ultralytics")
            sources = [
                p
                for p in (ROOT / "runs/A_reliability_20261203_plan/wheels").glob("*.whl")
                if not p.name.startswith("polars")
            ]
            sources += [ROOT / "runs/A_reliability_20261203_plan/yolo11s-seg.pt"]
            if args.sources_only:
                sources = []
            for name in ["reliability_run.py", "reliability_score.py"]:
                path = ROOT / "deployment/training" / name
                if path.exists():
                    sources.append(path)
            if args.r2:
                sources.append(ROOT / "deployment/training/reliability_r2_run.py")
            with node.open_sftp() as sftp:
                for source in sources:
                    dest = BASE + ("/wheels/" if source.suffix == ".whl" else "/") + source.name
                    try:
                        offset = sftp.stat(dest).st_size
                    except OSError:
                        offset = 0
                    if source.suffix == ".py":
                        offset = 0
                    if offset > source.stat().st_size:
                        raise ValueError("Remote file larger than source")
                    with source.open("rb") as src, sftp.open(dest, "ab" if offset else "wb") as dst:
                        src.seek(offset)
                        dst.set_pipelined(True)
                        while block := src.read(65536):
                            dst.write(block)
                    print("SYNCED", source.name, flush=True)
                    digest = hashlib.sha256(source.read_bytes()).hexdigest()
                    verification = execute(
                        node,
                        "python3 -c "
                        + shlex.quote(
                            f"import pathlib,hashlib; "
                            f"assert hashlib.sha256(pathlib.Path({dest!r}).read_bytes())"
                            f".hexdigest()=={digest!r}; print('SHA_VERIFIED',{source.name!r})"
                        ),
                        seconds=30,
                    )
                    if verification["exit_code"] != 0:
                        raise ValueError("Source integrity failed")
            result = dict(status="synced")
        elif args.action == "stage":
            package = ROOT / "runs/A_reliability_20261203_prepared"
            parts = json.loads((package / "parts.json").read_text())
            execute(node, "mkdir -p " + BASE + "/parts " + BASE + "/data")
            for item in parts:
                source = package / item["name"]
                remote = BASE + "/parts/" + item["name"]
                with node.open_sftp() as sftp:
                    try:
                        offset = sftp.stat(remote).st_size
                    except OSError:
                        offset = 0
                    if offset > source.stat().st_size:
                        raise ValueError("Remote part oversized")
                    with source.open("rb") as src, sftp.open(remote, "ab") as dst:
                        src.seek(offset)
                        dst.set_pipelined(True)
                        while block := src.read(65536):
                            dst.write(block)
                code = f"""
import pathlib,hashlib,tarfile
p=pathlib.Path({remote!r});assert hashlib.sha256(p.read_bytes()).hexdigest()=={item["sha256"]!r}
root=pathlib.Path({(BASE + "/data")!r})
with tarfile.open(p) as archive:
 for member in archive.getmembers():
  assert member.isfile() and (root/member.name).resolve().is_relative_to(root)
 archive.extractall(root,filter='data')
print('STAGED_SHA_VERIFIED',{item["name"]!r})
"""
                checked = execute(node, PYTHON + " -", code, seconds=40)
                if checked["exit_code"] != 0:
                    raise ValueError("Part failed")
            result = dict(status="data_staged", parts=len(parts))
        elif args.action == "check":
            code = """
import torch,torchvision,ultralytics,matplotlib,json
from ultralytics import YOLO
m=YOLO('/home/wangxiaoyu/rua/reliability_a/yolo11s-seg.pt')
print(json.dumps({'torch':torch.__version__,'torchvision':torchvision.__version__,
 'ultralytics':ultralytics.__version__,'matplotlib':matplotlib.__version__,
 'parameters':sum(p.numel() for p in m.model.parameters()),'cuda':torch.cuda.is_available()}))
"""
            result = execute(
                node,
                "env PYTHONPATH="
                + BASE
                + "/deps YOLO_CONFIG_DIR="
                + BASE
                + "/settings OMP_NUM_THREADS=4 timeout 70 "
                + PYTHON
                + " -u -",
                code,
                seconds=80,
            )
        elif args.action == "setup":
            command = (
                f"mkdir -p {BASE}/deps {BASE}/settings/Ultralytics; "
                f"{PYTHON} -m pip install --no-index --no-deps --target {BASE}/deps "
                f"{BASE}/wheels/*.whl > {BASE}/setup.log 2>&1; "
                f"cp {BASE}/deps/matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf "
                f"{BASE}/settings/Ultralytics/Arial.ttf"
            )
            result = execute(node, "timeout 180 bash -c " + shlex.quote(command), seconds=190)
        elif args.action == "status":
            code = f"""
import pathlib,json,subprocess
root=pathlib.Path({(BASE + "/" + args.job)!r})
for name in ['gpu_uuid.txt','training/results.csv','validation_selection.json','result.json']:
 p=root/name
 if p.exists():
  if name=='validation_selection.json':
   r=json.loads(p.read_text());s=r.get('summary',r.get('validation',{{}}))
   print(name,json.dumps({{'epoch':r.get('epoch',r.get('checkpoint_epoch')),
    'threshold':r.get('threshold'),'all_hits':s.get('hits'),'all_queries':s.get('visible_queries'),
    'primary_hits':r.get('primary_hits'),'primary_visible':r.get('primary_visible')}}),flush=True)
  elif name=='result.json':
   r=json.loads(p.read_text());print(name,json.dumps({{'test':r.get('test',r.get('summary')),
    'primary_target_test':r.get('primary_target_test'),'point_threshold_pass':r.get('point_threshold_pass')}}),flush=True)
  else:print(name, '\\n'.join(p.read_text().splitlines()[-3:]),flush=True)
p=root/'console.log'
if not p.exists():p=pathlib.Path({BASE!r})/({args.job!r}+'.console.log')
if p.exists():
 with p.open('rb') as handle:
  handle.seek(max(0,p.stat().st_size-6000))
  print('CONSOLE_END','\\n'.join(handle.read().decode(errors='replace').splitlines()[-8:]))
print(subprocess.run(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used',
 '--format=csv'],capture_output=True,text=True,timeout=12).stdout)
"""
            result = execute(
                node,
                "timeout 30 python3 -u -",
                code,
                seconds=40,
            )
        elif args.action == "start":
            if not args.pci:
                parser.error("--pci required")
            program = "reliability_r2_run.py" if args.r2 else "reliability_run.py"
            data_name = "data_r2" if args.r2 else "data"
            weights = (
                (BASE + "/A_reliability_20261203_terminal/snapshot.pt")
                if args.r2
                else BASE + "/yolo11s-seg.pt"
            )
            command = (
                f"env CUDA_VISIBLE_DEVICES=$A_RELIABILITY_GPU PYTHONPATH={BASE}/deps "
                f"YOLO_CONFIG_DIR={BASE}/settings OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
                f"MKL_NUM_THREADS=4 timeout --kill-after=20 7200 {PYTHON} -u "
                f"{BASE}/{program} --data {BASE}/{data_name} --out {BASE}/{args.job} "
                f"--weights {weights} > {BASE}/{args.job}/console.log 2>&1"
            )
            script = f"""set -eu
test ! -e {BASE}/{args.job}
mkdir {BASE}/{args.job}
A_RELIABILITY_GPU=$(python3 - <<'PY'
import subprocess
rows=subprocess.check_output(['nvidia-smi',
 '--query-gpu=index,pci.bus_id,memory.used,uuid','--format=csv,noheader,nounits'],
 text=True,timeout=12)
choices=[r.split(',')[3].strip() for r in rows.splitlines()
 if ({args.pci!r}=='auto' or r.split(',')[1].strip()=={args.pci!r})
 and int(r.split(',')[2])<128
 and r.split(',')[3].strip()!='GPU-00000000-0000-0000-0000-000000000000']
assert choices,'Reserved GPU unavailable'
print(choices[0])
PY
)
test "$A_RELIABILITY_GPU" != "GPU-00000000-0000-0000-0000-000000000000"
export A_RELIABILITY_GPU
printf '%s' "$A_RELIABILITY_GPU" > {BASE}/{args.job}/gpu_uuid.txt
timeout 12 nvidia-smi --query-gpu=index,pci.bus_id,uuid,memory.used --format=csv \\
 > {BASE}/{args.job}/gpu_before.csv
tmux new-session -d -s rua-{args.job} {shlex.quote("bash -c " + shlex.quote(command))}
"""
            result = execute(node, "bash -s", script, seconds=40)
        else:
            with node.open_sftp() as sftp:
                for name in sftp.listdir(BASE + "/" + args.job):
                    if args.json_only and not name.endswith((".json", ".jsonl", ".csv")):
                        continue
                    if name.endswith((".json", ".jsonl", ".csv", ".log", ".pt")):
                        sftp.get(BASE + "/" + args.job + "/" + name, str(local / name))
            result = dict(status="fetched")
    (local / f"{args.action}_{args.node}_{time.time_ns()}.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
