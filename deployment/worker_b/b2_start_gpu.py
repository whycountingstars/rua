import argparse
import hashlib
import json
import shlex

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection, stream_command


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["coder", "base"], required=True)
    parser.add_argument("--job", required=True)
    args = parser.parse_args()
    if not args.job.startswith("B2_") or not args.job.replace("_", "").isalnum():
        parser.error("B2_ job identifier required")
    run = REMOTE + "/logs/" + args.job
    with node_connection("207") as node:
        keepalive(node)
        stream_command(node, f"mkdir -p {REMOTE}/worker_b2")
        with node.open_sftp() as sftp:
            for path, name in [
                (ROOT / "deployment/worker_b/b2_gpu.py", "b2_gpu.py"),
                (
                    ROOT / "runs/B2_plan_20261203/historical_prompt.json.gz",
                    "historical_prompt.json.gz",
                ),
            ]:
                sftp.put(str(path), REMOTE + "/worker_b2/" + name)
        visual_digest = hashlib.sha256(
            (ROOT / "runs/B_plan_20261203/visual_bundle.json.gz").read_bytes()
        ).hexdigest()
        historical_digest = hashlib.sha256(
            (ROOT / "runs/B2_plan_20261203/historical_prompt.json.gz").read_bytes()
        ).hexdigest()
        verify = f"""
import gzip,hashlib
from pathlib import Path
source=Path('{REMOTE}/worker_b/visual_bundle.json.gz')
target=Path('{REMOTE}/worker_b2/visual_bundle.json.gz')
raw=source.read_bytes()
assert hashlib.sha256(raw).hexdigest()=={visual_digest!r},'Frozen source bundle mismatch'
if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()!={visual_digest!r}:
 target.rename(target.with_suffix('.partial_preserved'))
target.write_bytes(raw)
gzip.decompress(raw)
raw=Path('{REMOTE}/worker_b2/historical_prompt.json.gz').read_bytes()
assert hashlib.sha256(raw).hexdigest()=={historical_digest!r},'Historical upload mismatch'
gzip.decompress(raw)
print('B2_BUNDLES_VERIFIED')
"""
        status = stream_command(node, PYTHON + " -", verify)
        if status:
            return status
        command = (
            f"env CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
            "MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false timeout --signal=TERM --kill-after=20s "
            f"1200 {PYTHON} -u {REMOTE}/worker_b2/b2_gpu.py --mode {args.mode} --out {run}/output "
            f"> {run}/console.log 2>&1"
        )
        script = f"""set -eu
test ! -e {run}
python3 - <<'PY'
import os,subprocess
from pathlib import Path
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used','--format=csv,noheader,nounits'],text=True)
usage={{int(r.split(',')[0]):int(r.split(',')[1]) for r in rows.splitlines()}}
assert usage.get(0,999999)<128,'GPU 0 is occupied; no B2 model started'
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\\0')
 except (FileNotFoundError,PermissionError):continue
 assert b'/home/wangxiaoyu/rua/training_a/train_pilot.py' not in argv,'A training still running'
PY
mkdir {run}
nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total --format=csv \\
 > {run}/gpu_before.csv
tmux new-session -d -s rua-{args.job} {shlex.quote(command)}
"""
        status = stream_command(node, "bash -s", script)
        print(json.dumps(dict(job=args.job, mode=args.mode, status=status, gpu=0)))
        return status


if __name__ == "__main__":
    raise SystemExit(main())
