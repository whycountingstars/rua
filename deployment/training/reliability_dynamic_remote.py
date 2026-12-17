import argparse
import hashlib
import json
import shlex
import sys
import tarfile
from pathlib import Path

from reliability_remote import BASE, PYTHON, execute
from reliability_stage import keepalive

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["stage", "start", "fetch"])
    parser.add_argument("--model-job", default="A_reliability_20261203_r1_launch2")
    parser.add_argument("--job", default="A_reliability_20261203_dynamic")
    parser.add_argument("--data-name", default="dynamic_data", choices=["dynamic_data", "data_r2"])
    parser.add_argument("--gpu-source-job", default="A_reliability_20261203_r1_launch2")
    args = parser.parse_args()
    for value in [args.model_job, args.job, args.gpu_source_job]:
        assert value.startswith("A_reliability_") and value.replace("_", "").isalnum()
    data = ROOT / "runs/A_reliability_20261203_dynamic_data"
    local = ROOT / "runs" / (args.job + "_remote")
    local.mkdir(exist_ok=True)
    with node_connection("207") as node:
        keepalive(node)
        if args.action == "stage":
            parts = []
            files = [
                p
                for p in data.rglob("*")
                if p.is_file() and p.suffix not in [".gz"] and p.name != "payload.json"
            ]
            for index in range(0, len(files), 60):
                part = data / f"dynamic_{index // 60:03}.tar.gz"
                with tarfile.open(part, "w:gz") as archive:
                    for p in files[index : index + 60]:
                        archive.add(p, arcname=p.relative_to(data))
                parts.append(
                    dict(
                        name=part.name,
                        size=part.stat().st_size,
                        sha256=hashlib.sha256(part.read_bytes()).hexdigest(),
                    )
                )
            execute(node, "mkdir -p " + BASE + "/dynamic_parts " + BASE + "/dynamic_data")
            with node.open_sftp() as sftp:
                for item in parts:
                    src = data / item["name"]
                    remote = BASE + "/dynamic_parts/" + item["name"]
                    try:
                        offset = sftp.stat(remote).st_size
                    except OSError:
                        offset = 0
                    assert offset <= item["size"]
                    with src.open("rb") as origin, sftp.open(remote, "ab") as dest:
                        origin.seek(offset)
                        dest.set_pipelined(True)
                        while block := origin.read(65536):
                            dest.write(block)
                    print("UPLOADED", item["name"], flush=True)
                for name in [
                    "reliability_dynamic_run.py",
                    "reliability_run.py",
                    "reliability_score.py",
                ]:
                    sftp.put(str(ROOT / "deployment/training" / name), BASE + "/" + name)
            code = f"""
import pathlib,hashlib,tarfile,json
base=pathlib.Path({BASE!r});root=base/'dynamic_data'
for item in {parts!r}:
 p=base/'dynamic_parts'/item['name']
 assert hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256']
 with tarfile.open(p) as archive:
  for member in archive.getmembers():
   assert member.isfile() and (root/member.name).resolve().is_relative_to(root)
  archive.extractall(root,filter='data')
print('DYNAMIC_DATA_VERIFIED',flush=True)
"""
            result = execute(node, "timeout 60 python3 -u -", code, seconds=70)
        elif args.action == "start":
            with node.open_sftp() as sftp:
                for name in [
                    "reliability_dynamic_run.py",
                    "reliability_run.py",
                    "reliability_score.py",
                ]:
                    sftp.put(str(ROOT / "deployment/training" / name), BASE + "/" + name)
            source = BASE + "/" + args.model_job
            run = BASE + "/" + args.job
            code = f"""
import pathlib,json,subprocess
base=pathlib.Path({BASE!r});source=pathlib.Path({source!r})
assert (source/'result.json').exists(),'Primary terminal evaluation required'
gpu=(base/{args.gpu_source_job!r}/'gpu_uuid.txt').read_text()
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True,timeout=12)
used={{r.split(',')[0].strip():int(r.split(',')[1]) for r in rows.splitlines()}}
assert used.get(gpu,999999)<128,'Own GPU not released or unavailable'
print(gpu)
"""
            checked = execute(node, PYTHON + " -", code, seconds=30)
            if checked["exit_code"] != 0:
                raise ValueError("Dynamic GPU guard rejected")
            gpu = checked["output"].strip().splitlines()[-1]
            command = (
                f"env CUDA_VISIBLE_DEVICES={shlex.quote(gpu)} PYTHONPATH={BASE}/deps "
                f"YOLO_CONFIG_DIR={BASE}/settings OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
                f"timeout --kill-after=20 300 {PYTHON} -u {BASE}/reliability_dynamic_run.py "
                f"--model-result {source} --data {BASE}/{args.data_name} --out {run} "
                f"> {run}.console.log 2>&1"
            )
            result = execute(
                node,
                "tmux new-session -d -s rua-" + args.job + " " + shlex.quote(command),
                seconds=30,
            )
        else:
            with node.open_sftp() as sftp:
                for name in sftp.listdir(BASE + "/" + args.job):
                    if name.endswith((".json", ".jsonl")):
                        sftp.get(BASE + "/" + args.job + "/" + name, str(local / name))
            result = dict(status="fetched")
    (local / (args.action + ".json")).write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
