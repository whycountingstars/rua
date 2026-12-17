import argparse
import concurrent.futures
import hashlib
import json
import re
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).absolute().parents[4].parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--node", default="200")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.+-]+", args.name) or args.name in {".", ".."}:
        raise ValueError("invalid_artifact_name")
    digest = hashlib.file_digest(args.source.open("rb"), "sha256").hexdigest()
    if digest != args.sha256:
        raise ValueError("local_artifact_sha_mismatch")
    root = "/home/wangxiaoyu/rua/robot_campaign_20261211"
    part_root = root + "/uploads/" + args.name
    size, block_size = args.source.stat().st_size, 8 * 1024 * 1024
    count = (size + block_size - 1) // block_size
    started = time.monotonic()

    def worker(slot):
        receipts = []
        with node_connection(args.node) as client, args.source.open("rb") as source:
            for index in range(slot, count, args.workers):
                source.seek(index * block_size)
                data = source.read(min(block_size, size - index * block_size))
                sha = hashlib.sha256(data).hexdigest()
                destination = part_root + f"/{index:05d}.part"
                script = (
                    "import pathlib,sys,hashlib,json; "
                    f"p=pathlib.Path({destination!r}); "
                    "p.parent.mkdir(parents=True,exist_ok=True); "
                    f"expected={sha!r}; "
                    'exec("if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==expected:\\n'
                    ' print(json.dumps(dict(sha256=expected,cached=True)),flush=True);sys.exit(0)"); '
                    "print(json.dumps(dict(ready=True)),flush=True); "
                    "b=sys.stdin.buffer.read(); actual=hashlib.sha256(b).hexdigest(); "
                    "assert actual==expected; p.write_bytes(b); "
                    "print(json.dumps(dict(sha256=actual,cached=False)))"
                )
                stdin, stdout, stderr = client.exec_command("python3 -c " + shlex.quote(script))
                first = json.loads(stdout.readline())
                if not first.get("cached"):
                    stdin.channel.sendall(data)
                stdin.channel.shutdown_write()
                result, error = stdout.read().decode(), stderr.read().decode()
                code = stdout.channel.recv_exit_status()
                if code:
                    raise RuntimeError(dict(part=index, returncode=code, error=error))
                receipt = dict(
                    part=index,
                    bytes=len(data),
                    sha256=sha,
                    seconds=time.monotonic() - started,
                    response=first if first.get("cached") else json.loads(result),
                )
                receipts.append(receipt)
                print(json.dumps(receipt), flush=True)
        return receipts

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        all_receipts = [entry for batch in pool.map(worker, range(args.workers)) for entry in batch]
    script = (
        "import pathlib,hashlib,json; "
        f"root=pathlib.Path({part_root!r}); output=pathlib.Path({(root + '/' + args.name)!r}); "
        "h=hashlib.sha256(); f=output.open('wb'); "
        f'exec("for index in range({count}):\\n'
        " b=(root/f'{index:05d}.part').read_bytes(); f.write(b); h.update(b)\"); "
        f"f.close(); assert h.hexdigest()=={digest!r}; "
        "print(json.dumps(dict(path=str(output),sha256=h.hexdigest(),bytes=output.stat().st_size)))"
    )
    with node_connection(args.node) as client:
        _, stdout, stderr = client.exec_command("python3 -c " + shlex.quote(script))
        output, error = stdout.read().decode(), stderr.read().decode()
        code = stdout.channel.recv_exit_status()
    receipt = dict(
        returncode=code,
        seconds=time.monotonic() - started,
        parts=sorted(all_receipts, key=lambda item: item["part"]),
        stdout=output,
        stderr=error,
    )
    args.out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(dict(returncode=code, seconds=receipt["seconds"], result=output)), flush=True)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
