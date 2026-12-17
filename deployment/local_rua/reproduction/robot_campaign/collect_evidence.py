import argparse
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="207")
    parser.add_argument("--name", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.name):
        raise ValueError("invalid_snapshot_name")
    args.out.mkdir(exist_ok=False, parents=True)
    code = """
import hashlib,json,pathlib,tarfile
r=pathlib.Path(ROOT)
target=r/'evidence_snapshots'/NAME
target.parent.mkdir(exist_ok=True)
records=[]
paths=list((r/'logs').rglob('*'))+list(r.glob('*.exit'))+list(r.glob('*.json'))
for branch in ['F_pilot','R_pilot']:
 for sub in ['campaign/results','campaign/logs','campaign/evidence','campaign/splits']:
  paths.extend((r/branch/sub).rglob('*'))
 paths.extend((r/branch).glob('execution_environment*.json'))
with tarfile.open(target,'w:gz') as archive:
 for p in sorted(set(paths)):
  if not p.is_file() or p.is_symlink() or p.stat().st_size>10*1024*1024: continue
  if p.suffix not in {'.json','.jsonl','.log','.txt','.exit','.png','.jpg'}: continue
  data=p.read_bytes()
  records.append(dict(path=str(p.relative_to(r)),bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
  archive.add(p,arcname=str(p.relative_to(r)),recursive=False)
manifest=dict(files=records,archive=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),bytes=target.stat().st_size)
print(json.dumps(manifest))
""".replace("ROOT", repr(REMOTE_CODE)).replace("NAME", repr(args.name + ".tar.gz"))
    with node_connection(args.node) as client:
        result = run(client, "python3 -c " + shlex.quote(code))
        if result["returncode"]:
            raise RuntimeError(result)
        manifest = json.loads(result["stdout"])
        target = args.out / (args.name + ".tar.gz")
        with client.open_sftp() as sftp:
            sftp.get(manifest["archive"], str(target))
    actual = hashlib.sha256(target.read_bytes()).hexdigest()
    if actual != manifest["sha256"]:
        raise ValueError("snapshot_archive_integrity_failed")
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        json.dumps(dict(files=len(manifest["files"]), bytes=manifest["bytes"], sha256=actual)),
        flush=True,
    )


if __name__ == "__main__":
    main()
