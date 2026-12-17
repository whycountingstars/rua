import argparse
import hashlib
import json
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).absolute().parents[4].parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--node", default="200")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    target = args.destination
    if not target.startswith("/home/wangxiaoyu/rua/robot_campaign_20261211/"):
        raise ValueError("destination_outside_campaign")
    size = min(args.source.stat().st_size, args.limit or args.source.stat().st_size)
    script = (
        "import sys,pathlib,json,hashlib; "
        f"p=pathlib.Path({target!r}); p.parent.mkdir(parents=True,exist_ok=True); "
        "h=hashlib.sha256(); n=0; f=p.open('wb'); "
        'exec("while b:=sys.stdin.buffer.read(1048576):\\n f.write(b);h.update(b);n+=len(b)"); '
        "f.close(); print(json.dumps(dict(bytes=n,sha256=h.hexdigest())))"
    )
    with node_connection(args.node) as client:
        started = time.monotonic()
        stdin, stdout, stderr = client.exec_command("python3 -c " + shlex.quote(script))
        digest = hashlib.sha256()
        sent, last = 0, started
        with args.source.open("rb") as source:
            while sent < size:
                block = source.read(min(1024 * 1024, size - sent))
                stdin.channel.sendall(block)
                digest.update(block)
                sent += len(block)
                if time.monotonic() - last >= 20:
                    print(
                        json.dumps(dict(sent=sent, total=size, seconds=time.monotonic() - started)),
                        flush=True,
                    )
                    last = time.monotonic()
        stdin.channel.shutdown_write()
        output, error = stdout.read().decode(), stderr.read().decode()
        code = stdout.channel.recv_exit_status()
    elapsed = time.monotonic() - started
    receipt = dict(
        returncode=code,
        bytes=sent,
        seconds=elapsed,
        bytes_per_second=sent / elapsed,
        source_sha256=digest.hexdigest(),
        destination=target,
        stdout=output,
        stderr=error,
    )
    if not code:
        remote = json.loads(output)
        if remote != dict(bytes=sent, sha256=digest.hexdigest()):
            raise ValueError("stream_transfer_integrity_mismatch")
    args.out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt), flush=True)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
