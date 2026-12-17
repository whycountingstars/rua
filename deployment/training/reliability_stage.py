import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paramiko
from reliability_remote import BASE, execute

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def keepalive(node):
    transport = node.get_transport()
    while transport is not None:
        transport.set_keepalive(5)
        transport = getattr(transport.sock, "transport", None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--package", type=Path, default=ROOT / "runs/A_reliability_20261203_prepared"
    )
    parser.add_argument("--data-name", default="data")
    parser.add_argument("--parts-name", default="parts")
    args = parser.parse_args()
    assert all(value.replace("_", "").isalnum() for value in [args.data_name, args.parts_name])
    package = args.package
    parts = json.loads((package / "parts.json").read_text())
    events = []
    for attempt in range(10):
        try:
            with node_connection("207") as node:
                keepalive(node)
                execute(
                    node,
                    "mkdir -p " + BASE + "/" + args.parts_name + " " + BASE + "/" + args.data_name,
                )
                with node.open_sftp() as sftp:
                    sizes = {
                        item.filename: item.st_size
                        for item in sftp.listdir_attr(BASE + "/" + args.parts_name)
                    }
                remaining = [p for p in parts if sizes.get(p["name"]) != p["size"]]
                print(json.dumps(dict(attempt=attempt, remaining=len(remaining))), flush=True)

                def upload(item, sizes=sizes):
                    source = package / item["name"]
                    remote = BASE + "/" + args.parts_name + "/" + item["name"]
                    sftp = paramiko.SFTPClient.from_transport(
                        node.get_transport(),
                        window_size=16 * 1024 * 1024,
                        max_packet_size=128 * 1024,
                    )
                    sftp.get_channel().settimeout(90)
                    try:
                        offset = sizes.get(item["name"], 0)
                        if offset > item["size"]:
                            raise ValueError("Remote part oversized")
                        with source.open("rb") as src, sftp.open(remote, "ab") as dst:
                            src.seek(offset)
                            dst.set_pipelined(True)
                            while block := src.read(256 * 1024):
                                dst.write(block)
                        print("UPLOADED", item["name"], flush=True)
                    finally:
                        sftp.close()

                with ThreadPoolExecutor(max_workers=3) as pool:
                    list(pool.map(upload, remaining))
                code = f"""
import json,pathlib,hashlib,tarfile
base=pathlib.Path({BASE!r});root=base/{args.data_name!r}
parts={parts!r}
for item in parts:
 p=base/{args.parts_name!r}/item['name']
 assert p.stat().st_size==item['size']
 assert hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256'],item['name']
 with tarfile.open(p) as archive:
  for member in archive.getmembers():
   assert member.isfile() and (root/member.name).resolve().is_relative_to(root)
  archive.extractall(root,filter='data')
 print('VERIFIED_EXTRACTED',item['name'],flush=True)
audit=json.loads((root/'audit.json').read_text())
for name in audit.get('remote_reuse_static_files',[]):
 source=base/'data'/name;target=root/name
 target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists():
  import os
  os.link(source,target)
rows=[json.loads(line) for line in (root/'manifest.jsonl').read_text().splitlines()]
allowed={{r['image'] for r in rows}}
for p in (root/'images').rglob('*.jpg'):
 assert str(p.relative_to(root)) in allowed
for row in rows:
 assert hashlib.sha256((root/row['image']).read_bytes()).hexdigest()==row['image_sha256']
print(json.dumps({{'frames':len(rows),'manifest_sha256':hashlib.sha256((root/'manifest.jsonl').read_bytes()).hexdigest(),'plan_sha256':hashlib.sha256((root/'plan.json').read_bytes()).hexdigest()}}),flush=True)
"""
                result = execute(node, "timeout 120 python3 -u -", code, seconds=130)
                if result["exit_code"] != 0:
                    raise ValueError("Remote payload verification failed")
                events.append(dict(attempt=attempt, result=result))
                (package / "stage_final.json").write_text(json.dumps(events, indent=2))
                return
        except Exception as exc:
            events.append(dict(attempt=attempt, error=f"{type(exc).__name__}: {exc}"))
            (package / "stage_attempts.json").write_text(json.dumps(events, indent=2))
            print("STAGE_RETRY", attempt, type(exc).__name__, flush=True)
            time.sleep(2)
    raise RuntimeError("Bounded upload retries exhausted")


if __name__ == "__main__":
    main()
