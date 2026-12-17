import argparse
import hashlib
import json
import sys
from pathlib import Path

from reliability_remote import BASE, execute
from reliability_stage import keepalive

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    parser.add_argument("--source-job", default="A_reliability_20261203_r1_launch2")
    parser.add_argument("--metadata-only", action="store_true")
    args = parser.parse_args()
    for value in [args.job, args.source_job]:
        assert value.startswith("A_reliability_") and value.replace("_", "").isalnum()
    out = ROOT / "runs" / (args.job + "_remote")
    out.mkdir(exist_ok=True)
    code = f"""
import pathlib,json,hashlib,os,subprocess
base=pathlib.Path({BASE!r});job=base/{args.job!r};source=base/{args.source_job!r}
result=json.loads((job/'result.json').read_text())
expected=result.get('checkpoint_sha256') or result.get('artifact_sha256')
files=[]
for name in ['snapshot.pt','best.pt','selected.pt']:
 p=job/name
 if p.exists():
  digest=hashlib.sha256(p.read_bytes()).hexdigest();assert digest==expected
  files.append({{'name':name,'size':p.stat().st_size,'sha256':digest}})
matching=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=[a.decode(errors='replace') for a in (p/'cmdline').read_bytes().split(b'\\0')]
 except OSError:continue
 programs=[str(base/n) for n in ['reliability_run.py','reliability_r2_run.py',
  'reliability_validate_snapshot.py','reliability_terminal.py']]
 if any(program in argv for program in programs):matching.append({{'pid':p.name,'argv':argv}})
print(json.dumps({{'remaining_A_reliability_processes':matching,'checkpoint_files':files}}),flush=True)
assert not matching,'Own training/inference still active'
print(subprocess.run(['nvidia-smi','--query-gpu=index,pci.bus_id,uuid,memory.used,utilization.gpu','--format=csv'],capture_output=True,text=True,timeout=12).stdout)
manifest={{'files':files,'expected_checkpoint_sha256':expected}}
(job/'artifact_manifest.json').write_text(json.dumps(manifest,indent=2))
"""
    with node_connection("207") as node:
        keepalive(node)
        result = execute(node, "timeout 50 python3 -u -", code, seconds=60)
        (out / "final_remote_check.json").write_text(json.dumps(result, indent=2))
        if result["exit_code"] != 0:
            raise ValueError("Remote finalization failed")
        with node.open_sftp() as sftp:
            sftp.get_channel().settimeout(40)
            for name in sftp.listdir(BASE + "/" + args.job):
                if args.metadata_only and name.endswith(".pt"):
                    continue
                if not name.endswith((".json", ".jsonl", ".pt", ".csv")):
                    continue
                remote = BASE + "/" + args.job + "/" + name
                target = out / name
                size = sftp.stat(remote).st_size
                offset = target.stat().st_size if target.exists() else 0
                if target.suffix != ".pt":
                    offset = 0
                with sftp.open(remote, "rb") as src, target.open("ab" if offset else "wb") as dst:
                    src.prefetch(size)
                    src.seek(offset)
                    while offset < size:
                        block = src.read(min(65536, size - offset))
                        if not block:
                            raise ValueError("Incomplete artifact")
                        dst.write(block)
                        offset += len(block)
                print("FETCHED", name, size, flush=True)
            for name in [
                "gpu_uuid.txt",
                "gpu_before.csv",
                "training/results.csv",
                "training/args.yaml",
            ]:
                try:
                    sftp.get(
                        BASE + "/" + args.source_job + "/" + name,
                        str(out / ("source_" + name.replace("/", "_"))),
                    )
                except OSError:
                    pass
        manifest = json.loads((out / "artifact_manifest.json").read_text())
        for item in manifest["files"]:
            if args.metadata_only:
                continue
            target = out / item["name"]
            assert target.stat().st_size == item["size"]
            assert hashlib.sha256(target.read_bytes()).hexdigest() == item["sha256"]
        print(
            "REMOTE_METADATA_FETCHED" if args.metadata_only else "LOCAL_CHECKPOINT_SHA_VERIFIED",
            manifest["expected_checkpoint_sha256"],
            flush=True,
        )


if __name__ == "__main__":
    main()
