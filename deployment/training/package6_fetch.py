import argparse
import hashlib
import json
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paramiko
from reliability_remote import BASE, execute, node_connection
from reliability_stage import keepalive


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="204")
    parser.add_argument("--job", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--weights", action="store_true")
    args = parser.parse_args()
    if not args.job.startswith("A_dense_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid job")
    args.out.mkdir(parents=True, exist_ok=True)
    code = f"""
import pathlib,hashlib,json,tarfile
root=pathlib.Path({BASE!r})/{args.job!r}
weights={args.weights!r}
required='complete.json' if ('pair' in root.name or 'crossview' in root.name) else 'result.json'
assert (root/required).exists(),'Job not terminal; do not fetch partial results as final'
kind='weights' if weights else 'results'
source=root/'selected.pt' if weights else root/'download_results.tar.gz'
if not weights:
 files=[p for p in root.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.npz']
  and not any(v.startswith('download_') for v in p.relative_to(root).parts)]
 with tarfile.open(source,'w:gz') as archive:
  for p in files:archive.add(p,arcname=p.relative_to(root))
  for name in ['.console.log','_device.json']:
   p=pathlib.Path(str(root)+name)
   if p.exists():archive.add(p,arcname='resource'+name)
  folder='package6_evaluation_code' if 'pair' in root.name else 'package6_code'
  if 'crossview' in root.name:folder='package6_crossview_code'
  for p in (pathlib.Path({BASE!r})/folder).glob('*.py'):
   archive.add(p,arcname='code/'+p.name)
parts=root/('download_'+kind+'_parts');parts.mkdir(exist_ok=True)
manifest=[]
with source.open('rb') as handle:
 i=0
 while block:=handle.read(1024*1024):
  p=parts/f'part_{{i:03}}.bin';p.write_bytes(block)
  manifest.append(dict(name=p.name,size=len(block),sha256=hashlib.sha256(block).hexdigest()));i+=1
print(json.dumps(dict(name=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
 size=source.stat().st_size,parts=manifest,parts_dir=str(parts))),flush=True)
"""
    with node_connection(args.node) as node:
        keepalive(node)
        result = execute(node, "timeout 90 python3 -u -", code, seconds=100)
        if result["exit_code"] != 0:
            raise ValueError("Remote bundle failed")
        manifest = json.loads(result["output"])
        (
            args.out / ("weights_manifest.json" if args.weights else "results_manifest.json")
        ).write_text(json.dumps(manifest, indent=2))
        chunks = args.out / ("weight_parts" if args.weights else "result_parts")
        chunks.mkdir(exist_ok=True)

        def download(item):
            dest = chunks / item["name"]
            if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == item["sha256"]:
                return
            sftp = paramiko.SFTPClient.from_transport(node.get_transport())
            sftp.get_channel().settimeout(45)
            try:
                with sftp.open(manifest["parts_dir"] + "/" + item["name"], "rb") as source:
                    source.prefetch(item["size"])
                    content = source.read()
                if (
                    len(content) != item["size"]
                    or hashlib.sha256(content).hexdigest() != item["sha256"]
                ):
                    raise ValueError("Part SHA mismatch")
                dest.write_bytes(content)
                print("VERIFIED", item["name"], flush=True)
            finally:
                sftp.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(download, manifest["parts"]))
    artifact = args.out / manifest["name"]
    with artifact.open("wb") as handle:
        for part in manifest["parts"]:
            handle.write((chunks / part["name"]).read_bytes())
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError("Whole artifact SHA mismatch")
    if not args.weights:
        with tarfile.open(artifact) as archive:
            for member in archive.getmembers():
                if not member.isfile() or not (args.out / member.name).resolve().is_relative_to(
                    args.out.resolve()
                ):
                    raise ValueError("Unsafe archive entry")
            archive.extractall(args.out, filter="data")
    print("LOCAL_WHOLE_SHA_VERIFIED", artifact.name, manifest["sha256"], flush=True)


if __name__ == "__main__":
    main()
