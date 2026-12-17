import argparse
import base64
import hashlib
import json
import shlex
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", type=Path, nargs="+", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.job not in {path.name for path in args.files}:
        raise ValueError("job_must_be_in_uploaded_files")
    if not args.session.startswith("rua-") or any(
        char not in "abcdefghijklmnopqrstuvwxyz0123456789-" for char in args.session
    ):
        raise ValueError("invalid_task_session_name")
    files = {
        path.name: dict(
            data=base64.b64encode(path.read_bytes()).decode(),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in args.files
    }
    if len(files) != len(args.files):
        raise ValueError("duplicate_delivery_basename")
    payload = f"""import base64,hashlib,json,pathlib
root=pathlib.Path({REMOTE_CODE!r})
files=json.loads({json.dumps(files)!r})
for name,item in files.items():
 p=root/name
 data=base64.b64decode(item['data'])
 if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('delivery_integrity')
 if p.exists() and p.read_bytes()!=data:raise ValueError('refuse_existing_different_source:'+name)
 p.write_bytes(data)
print(json.dumps({{'files':{{name:item['sha256'] for name,item in files.items()}}}}))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", payload)
        if receipt["returncode"] == 0:
            command = (
                "tmux new-session -d -s "
                + shlex.quote(args.session)
                + " "
                + shlex.quote("bash " + shlex.quote(REMOTE_CODE + "/" + args.job))
            )
            receipt["launch"] = run(client, command)
    args.out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))
    if receipt["returncode"] or receipt.get("launch", {}).get("returncode"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
