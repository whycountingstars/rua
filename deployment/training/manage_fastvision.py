import argparse
import hashlib
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402

REMOTE = "/home/wangxiaoyu/rua/training_a_latency"
PYTHON = "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["stage", "code", "start", "status", "fetch"])
    parser.add_argument("--job", default="A_fastvision_20261203_r1")
    parser.add_argument("--plan", type=Path, default=ROOT / "runs/A_fastvision_20261203_r1_plan")
    parser.add_argument("--gpu", type=int, default=1)
    parser.add_argument("--expected-pci", default="00000000:89:00.0")
    parser.add_argument("--fused", action="store_true")
    parser.add_argument("--reuse-data", default=None)
    parser.add_argument("--auto-pci", action="store_true")
    args = parser.parse_args()
    if not args.job.startswith("A_fastvision_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid independent A job")
    run = "/home/wangxiaoyu/rua/logs/" + args.job
    data = REMOTE + "/data_" + args.job
    if args.reuse_data:
        if (
            not args.reuse_data.startswith("A_fastvision_")
            or not args.reuse_data.replace("_", "").isalnum()
        ):
            parser.error("Invalid reused independent data job")
        data = REMOTE + "/data_" + args.reuse_data
    with node_connection("207") as node:
        transport = node.get_transport()
        while transport is not None:
            transport.set_keepalive(5)
            transport = getattr(transport.sock, "transport", None)
        if args.action in {"stage", "code"}:
            stream_command(node, "mkdir -p " + shlex.quote(REMOTE))
            payload = args.plan / "payload.tar.gz"
            digest = hashlib.sha256(payload.read_bytes()).hexdigest()
            with node.open_sftp() as sftp:
                for name in (
                    "fastvision_run.py",
                    "fastvision_head.py",
                    "fastvision_fused_run.py",
                    "fused_features.py",
                ):
                    sftp.put(str(ROOT / "deployment/training" / name), REMOTE + "/" + name)
                if args.action == "code":
                    print("SOURCE_SYNCED")
                    return
                remote_payload = REMOTE + "/" + args.job + ".tar.gz"
                try:
                    offset = sftp.stat(remote_payload).st_size
                except OSError:
                    offset = 0
                if offset > payload.stat().st_size:
                    raise ValueError("Remote upload larger than local; choose new job")
                with payload.open("rb") as source, sftp.open(remote_payload, "ab") as target:
                    target.set_pipelined(True)
                    source.seek(offset)
                    while block := source.read(65536):
                        target.write(block)
                        offset += len(block)
                        if offset % (1024 * 1024) == 0:
                            print("UPLOADED_BYTES", offset, flush=True)
            code = f"""
import pathlib,hashlib,tarfile
p=pathlib.Path({(REMOTE + "/" + args.job + ".tar.gz")!r})
assert hashlib.sha256(p.read_bytes()).hexdigest()=={digest!r}
root=pathlib.Path({data!r});root.mkdir(exist_ok=False)
with tarfile.open(p) as a:
 for m in a.getmembers():
  assert m.isfile() and (root/m.name).resolve().is_relative_to(root)
 a.extractall(root,filter='data')
print('STAGED_VERIFIED',{digest!r})
"""
            return stream_command(node, PYTHON + " -", code)
        if args.action == "start":
            gpu_value = "${A_FASTVISION_GPU}" if args.auto_pci else str(args.gpu)
            program = "fastvision_fused_run.py" if args.fused else "fastvision_run.py"
            command = (
                f"env CUDA_VISIBLE_DEVICES={gpu_value} OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
                f"MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false timeout --signal=TERM "
                f"--kill-after=20s 2700 {PYTHON} -u {REMOTE}/{program} "
                f"--data {data} --out {run}/output > {run}/console.log 2>&1"
            )
            select = f"""
import subprocess
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used',
 '--format=csv,noheader,nounits'],text=True)
choices=[int(r.split(',')[0]) for r in rows.splitlines()
 if r.split(',')[1].strip()=={args.expected_pci!r} and int(r.split(',')[2])<128]
assert len(choices)==1,'Reserved PCI unavailable or occupied'
print(choices[0])
"""
            selector = (
                "A_FASTVISION_GPU="
                + "$(python3 - <<'PY'\n"
                + select
                + "\nPY\n)\nexport A_FASTVISION_GPU\n"
                if args.auto_pci
                else ""
            )
            script = f"""
set -eu
test -d {data}
test ! -e {run}
mkdir {run}
{selector}
nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total \\
 --format=csv > {run}/gpu_before.csv
nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory \\
 --format=csv > {run}/processes_before.csv
python3 - <<'PY'
import subprocess
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used',
 '--format=csv,noheader,nounits'],text=True)
used={{int(r.split(',')[0]):int(r.split(',')[2]) for r in rows.splitlines()}}
pci={{int(r.split(',')[0]):r.split(',')[1].strip() for r in rows.splitlines()}}
gpu=int(__import__('os').environ['A_FASTVISION_GPU']) if {args.auto_pci!r} else {args.gpu}
assert used.get(gpu,999999)<128,'A chosen GPU is no longer idle'
assert pci.get(gpu)=={args.expected_pci!r},'GPU mapping changed; refuse blind launch'
PY
tmux new-session -d -s rua-{args.job} {shlex.quote(command)}
"""
            return stream_command(node, "bash -s", script)
        if args.action == "status":
            return stream_command(
                node,
                "bash -s",
                f"""
tail -n 8 {run}/console.log
test ! -f {run}/output/result.json || cat {run}/output/result.json
nvidia-smi --query-gpu=index,pci.bus_id,memory.used,utilization.gpu --format=csv
""",
            )
        dest = ROOT / "runs" / (args.job + "_results")
        dest.mkdir(exist_ok=True)
        with node.open_sftp() as sftp:
            for name in ("console.log", "gpu_before.csv", "processes_before.csv"):
                sftp.get(run + "/" + name, str(dest / name))
            for name in sftp.listdir(run + "/output"):
                if name.endswith((".json", ".jsonl")):
                    sftp.get(run + "/output/" + name, str(dest / name))
        print(json.dumps(dict(fetched=str(dest))))


if __name__ == "__main__":
    main()
