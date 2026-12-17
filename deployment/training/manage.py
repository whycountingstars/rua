import argparse
import hashlib
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402

REMOTE = "/home/wangxiaoyu/rua/training_a"
PYTHON = "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python"
GPU_QUERY = (
    "nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total,"
    "utilization.gpu --format=csv"
)
PROCESS_QUERY = "nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["probe", "stage", "start", "status", "fetch", "stop", "artifact"]
    )
    parser.add_argument("--job", default="A_locator_20261203_r1")
    parser.add_argument("--node", choices=["200", "204", "207"], default="207")
    parser.add_argument("--plan", type=Path, default=ROOT / "runs/A_locator_pilot_plan_20261203_v1")
    parser.add_argument("--gpu", type=int, default=0)
    args = parser.parse_args()
    job = args.job
    if not job.startswith("A_locator_") or not job.replace("_", "").isalnum():
        parser.error("Expected A_locator_ task job identifier")
    run = "/home/wangxiaoyu/rua/logs/" + job
    data = REMOTE + "/data_" + job
    session = "rua-" + job
    dest = ROOT / "runs" / (job + "_results")
    with node_connection(args.node) as node:
        transport = node.get_transport()
        while transport is not None:
            transport.set_keepalive(5)
            transport = getattr(transport.sock, "transport", None)
        if args.action == "probe":
            dest.mkdir(exist_ok=True)
            script = (
                GPU_QUERY
                + "\n"
                + PROCESS_QUERY
                + """\n
tmux list-sessions 2>/dev/null || true
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import torch,transformers
print({"torch":torch.__version__,"transformers":transformers.__version__,"cuda":torch.cuda.is_available(),"count":torch.cuda.device_count()})
PY
"""
            )
            stdin, stdout, stderr = node.exec_command("bash -s")
            stdin.write(script)
            stdin.channel.shutdown_write()
            output, errors = stdout.read().decode(), stderr.read().decode()
            (dest / "probe.txt").write_text(output + errors, encoding="utf-8")
            print(output + errors)
            return
        if args.action == "stage":
            stream_command(node, "mkdir -p " + shlex.quote(REMOTE))
            payload = args.plan / "payload.tar.gz"
            digest = hashlib.sha256(payload.read_bytes()).hexdigest()
            with node.open_sftp() as sftp:
                for path in (ROOT / "deployment/training").glob("*.py"):
                    if not path.name.startswith("test_") and path.name != "manage.py":
                        sftp.put(str(path), REMOTE + "/" + path.name)
                sftp.put(str(payload), REMOTE + "/" + job + ".tar.gz")
            code = f"""
import tarfile,hashlib,pathlib,json
p=pathlib.Path({(REMOTE + "/" + job + ".tar.gz")!r})
assert hashlib.sha256(p.read_bytes()).hexdigest()=={digest!r}
root=pathlib.Path({data!r})
if not root.exists():
    root.mkdir()
    with tarfile.open(p) as a:
        for m in a.getmembers():
            target=(root/m.name).resolve()
            assert target.is_relative_to(root) and m.isfile()
        a.extractall(root,filter="data")
print(json.dumps({{"status":"staged","sha256":{digest!r},"data":str(root)}}))
"""
            return stream_command(node, PYTHON + " -", code)
        if args.action == "start":
            command = (
                f"env CUDA_VISIBLE_DEVICES={args.gpu} OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
                "MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false "
                f"timeout --signal=TERM --kill-after=20s 2700 {PYTHON} -u "
                f"{REMOTE}/train_pilot.py --data {data} --out {run}/output "
                f"> {run}/training.log 2>&1"
            )
            script = f"""
set -eu
test -d {shlex.quote(data)}
test ! -e {shlex.quote(run)}
mkdir {shlex.quote(run)}
{GPU_QUERY} > {run}/gpu_before.csv
{PROCESS_QUERY} > {run}/processes_before.csv
python3 - <<'PY'
import subprocess
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used','--format=csv,noheader,nounits'],text=True)
usage={{int(r.split(',')[0]):int(r.split(',')[1]) for r in rows.splitlines()}}
assert usage.get({args.gpu},999999)<128,'Chosen GPU no longer idle'
PY
tmux new-session -d -s {session} {shlex.quote(command)}
"""
            return stream_command(node, "bash -s", script)
        if args.action == "status":
            return stream_command(
                node,
                "bash -s",
                f"""
tail -n 9 {run}/training.log 2>/dev/null || true
test ! -f {run}/output/result.json || cat {run}/output/result.json
nvidia-smi --query-gpu=index,memory.used,utilization.gpu --format=csv
""",
            )
        if args.action == "fetch":
            dest.mkdir(exist_ok=True)
            with node.open_sftp() as sftp:
                for name in ("training.log", "gpu_before.csv", "processes_before.csv"):
                    sftp.get(run + "/" + name, str(dest / name))
                for name in sftp.listdir(run + "/output"):
                    if name.endswith((".json", ".jsonl")):
                        sftp.get(run + "/output/" + name, str(dest / name))
            stdin, stdout, stderr = node.exec_command(GPU_QUERY)
            (dest / "gpu_latest.csv").write_bytes(stdout.read())
            print("COLLECTED", dest)
            return
        if args.action == "artifact":
            dest.mkdir(exist_ok=True)
            with node.open_sftp() as sftp:
                local_path = dest / "adapter_final.pt"
                remote_path = run + "/output/adapter_final.pt"
                total = sftp.stat(remote_path).st_size
                offset = local_path.stat().st_size if local_path.exists() else 0
                with sftp.open(remote_path, "rb") as source, local_path.open("ab") as target:
                    source.seek(offset)
                    while offset < total:
                        block = source.read(min(65536, total - offset))
                        if not block:
                            raise RuntimeError("Incomplete adapter stream")
                        target.write(block)
                        target.flush()
                        offset += len(block)
                        if offset % (1024 * 1024) == 0 or offset == total:
                            print("ADAPTER_BYTES", offset, total, flush=True)
                remote_result = sftp.open(run + "/output/result.json")
                recorded = json.loads(remote_result.read())
                remote_result.close()
            actual = hashlib.sha256((dest / "adapter_final.pt").read_bytes()).hexdigest()
            if actual != recorded["adapter_sha256"]:
                raise RuntimeError("Downloaded adapter SHA256 mismatch")
            print("ADAPTER_VERIFIED", actual)
            return
        if args.action == "stop":
            code = f"""
import pathlib,os,signal,time
needle={REMOTE + "/train_pilot.py"!r}
output={run + "/output"!r}
for p in pathlib.Path('/proc').iterdir():
    if not p.name.isdigit() or p.stat().st_uid!=os.getuid():continue
    try:argv=(p/'cmdline').read_bytes().split(b'\\0')
    except OSError:continue
    decoded=[a.decode(errors='replace') for a in argv]
    if needle in decoded and output in decoded:
        os.kill(int(p.name),signal.SIGTERM)
        print('SIGTERM',p.name)
time.sleep(2)
"""
            stream_command(node, PYTHON + " -", code)
            return stream_command(
                node, "nvidia-smi --query-gpu=index,memory.used,utilization.gpu --format=csv"
            )


if __name__ == "__main__":
    main()
