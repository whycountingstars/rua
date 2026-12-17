import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from reliability_remote import BASE, execute, node_connection  # noqa: E402
from reliability_stage import keepalive  # noqa: E402


def main():
    out = ROOT / "runs/A_hybrid_20261204_onnx"
    parts = out / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    with node_connection("204") as node:
        keepalive(node)
        result = execute(
            node,
            "python3 -u -",
            f"""
import pathlib,hashlib,json
root=pathlib.Path({BASE!r})/'hybrid7_export';source=root/'locator.onnx'
meta=json.loads((root/'manifest.json').read_text())
assert hashlib.sha256(source.read_bytes()).hexdigest()==meta['sha256']
parts=root/'parts';parts.mkdir(exist_ok=True);items=[]
with source.open('rb') as handle:
 i=0
 while block:=handle.read(1048576):
  name=f'part_{{i:03}}.bin';(parts/name).write_bytes(block)
  items.append(dict(name=name,bytes=len(block),sha256=hashlib.sha256(block).hexdigest()));i+=1
print(json.dumps(dict(manifest=meta,parts=items)))
""",
            seconds=45,
        )
        if result["exit_code"]:
            raise RuntimeError("Remote ONNX splitting failed")
        report = json.loads(result["output"])
        (out / "artifact.json").write_text(json.dumps(report, indent=2))

        def fetch(item):
            dest = parts / item["name"]
            if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == item["sha256"]:
                return
            sftp = paramiko.SFTPClient.from_transport(node.get_transport())
            sftp.get_channel().settimeout(45)
            try:
                with sftp.open(BASE + "/hybrid7_export/parts/" + item["name"], "rb") as source:
                    source.prefetch(item["bytes"])
                    data = source.read()
                if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                    raise ValueError("ONNX part mismatch")
                dest.write_bytes(data)
                print("PART_VERIFIED", item["name"], flush=True)
            finally:
                sftp.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(fetch, report["parts"]))
    dest = out / "locator.onnx"
    with dest.open("wb") as handle:
        for item in report["parts"]:
            handle.write((parts / item["name"]).read_bytes())
    if hashlib.sha256(dest.read_bytes()).hexdigest() != report["manifest"]["sha256"]:
        raise ValueError("ONNX whole SHA mismatch")
    print("LOCAL_ONNX_SHA_VERIFIED", report["manifest"]["sha256"], flush=True)


if __name__ == "__main__":
    main()
