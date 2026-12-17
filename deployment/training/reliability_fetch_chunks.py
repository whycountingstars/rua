import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paramiko
from reliability_remote import BASE, execute
from reliability_stage import keepalive

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", default="A_reliability_20261203_terminal")
    parser.add_argument(
        "--filename",
        default="snapshot.pt",
        choices=["snapshot.pt", "selected.pt", "best.pt", "inference.pt"],
    )
    args = parser.parse_args()
    job = args.job
    assert job.startswith("A_reliability_") and job.replace("_", "").isalnum()
    local = ROOT / "runs" / (job + "_remote")
    parts_dir = local / "checkpoint_parts"
    parts_dir.mkdir(exist_ok=True)
    code = f"""
import pathlib,json,hashlib
root=pathlib.Path({(BASE + "/" + job)!r});source=root/{args.filename!r}
parts=root/'checkpoint_parts';parts.mkdir(exist_ok=True)
manifest=[]
with source.open('rb') as handle:
 i=0
 while data:=handle.read(1024*1024):
  path=parts/f'part_{{i:03}}.bin'
  if not path.exists():path.write_bytes(data)
  assert hashlib.sha256(path.read_bytes()).hexdigest()==hashlib.sha256(data).hexdigest()
  manifest.append({{'name':path.name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}});i+=1
(root/'checkpoint_parts.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps(manifest),flush=True)
"""
    with node_connection("207") as node:
        keepalive(node)
        result = execute(node, "timeout 40 python3 -u -", code, seconds=50)
        if result["exit_code"] != 0:
            raise ValueError("Split failed")
        parts = json.loads(result["output"])
        (local / "checkpoint_parts.json").write_text(json.dumps(parts, indent=2))

        def fetch(item):
            path = parts_dir / item["name"]
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]:
                return
            sftp = paramiko.SFTPClient.from_transport(node.get_transport())
            sftp.get_channel().settimeout(45)
            try:
                with (
                    sftp.open(
                        BASE + "/" + job + "/checkpoint_parts/" + item["name"], "rb"
                    ) as source,
                    path.open("wb") as dest,
                ):
                    count = 0
                    while count < item["size"]:
                        block = source.read(min(32768, item["size"] - count))
                        if not block:
                            raise ValueError("Incomplete part")
                        dest.write(block)
                        count += len(block)
                assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
                print("FETCHED_VERIFIED", item["name"], flush=True)
            finally:
                sftp.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(fetch, parts))
        with (local / args.filename).open("wb") as target:
            for item in parts:
                target.write((parts_dir / item["name"]).read_bytes())
        manifest = json.loads((local / "artifact_manifest.json").read_text())
        actual = hashlib.sha256((local / args.filename).read_bytes()).hexdigest()
        expected = manifest["expected_checkpoint_sha256"]
        if args.filename == "inference.pt":
            with node.open_sftp() as sftp:
                sftp.get(
                    BASE + "/" + job + "/inference_manifest.json",
                    str(local / "inference_manifest.json"),
                )
            expected = json.loads((local / "inference_manifest.json").read_text())[
                "inference_sha256"
            ]
        assert actual == expected
        print("FULL_CHECKPOINT_VERIFIED", actual, flush=True)


if __name__ == "__main__":
    main()
