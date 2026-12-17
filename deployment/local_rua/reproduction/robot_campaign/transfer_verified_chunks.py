import argparse
import concurrent.futures
import hashlib
import json
import shlex
import time
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--remote-name", required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if Path(args.remote_name).name != args.remote_name or "/" in args.remote_name:
        raise ValueError("basename_required")
    with args.source.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != args.sha256:
            raise ValueError("local_whole_sha_mismatch")
    size, chunk = args.source.stat().st_size, 16 * 1024 * 1024
    root = REMOTE_CODE + "/overnight_20261212"
    parts = root + "/" + args.remote_name + ".parts"
    count = (size + chunk - 1) // chunk
    started = time.monotonic()

    def upload(index):
        with args.source.open("rb") as handle:
            handle.seek(index * chunk)
            data = handle.read(chunk)
        digest = hashlib.sha256(data).hexdigest()
        script = f"""import hashlib,pathlib,sys
p=pathlib.Path({parts!r})/{(str(index).zfill(4) + ".bin")!r}
p.parent.mkdir(exist_ok=True)
if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()=={digest!r}:
 print('cached',flush=True);sys.exit(0)
print('ready',flush=True)
data=sys.stdin.buffer.read({len(data)})
if len(data)!={len(data)} or hashlib.sha256(data).hexdigest()!={digest!r}:
 raise ValueError('chunk_integrity')
p.with_suffix('.part').write_bytes(data);p.with_suffix('.part').replace(p)
print('verified',flush=True)
"""
        for attempt in range(30):
            try:
                with node_connection("207") as client:
                    stdin, stdout, stderr = client.exec_command(
                        "python3 -c " + shlex.quote(script), timeout=180
                    )
                    response = stdout.readline().strip()
                    if response == "ready":
                        stdin.channel.sendall(data)
                    elif response != "cached":
                        raise RuntimeError("unexpected_transfer_handshake")
                    stdin.channel.shutdown_write()
                    rest, error = stdout.read().decode(), stderr.read().decode()
                    if stdout.channel.recv_exit_status():
                        raise RuntimeError(error)
                row = dict(index=index, bytes=len(data), sha256=digest, response=response + rest)
                print(json.dumps(row), flush=True)
                return row
            except Exception as error:
                print(
                    json.dumps(dict(index=index, attempt=attempt, error=type(error).__name__)),
                    flush=True,
                )
                if attempt == 29:
                    raise
                time.sleep(min(20, 2 * (attempt + 1)))

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(upload, range(count)))
    script = f"""import hashlib,json,pathlib
root=pathlib.Path({root!r});parts=pathlib.Path({parts!r})
target=root/{args.remote_name!r};partial=target.with_suffix(target.suffix+'.joining')
digest=hashlib.sha256()
with partial.open('wb') as handle:
 for index in range({count}):
  data=(parts/(str(index).zfill(4)+'.bin')).read_bytes();handle.write(data);digest.update(data)
if partial.stat().st_size!={size} or digest.hexdigest()!={args.sha256!r}:
 raise ValueError('remote_whole_sha_mismatch')
if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()!={args.sha256!r}:
 raise ValueError('refuse_different_existing_target')
partial.replace(target)
receipt={{'path':str(target),'bytes':target.stat().st_size,'sha256':digest.hexdigest(),'verified':True}}
(root/({args.remote_name!r}+'.verified.json')).write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    for attempt in range(10):
        try:
            with node_connection("207") as client:
                receipt = run(client, "python3 -", script)
            break
        except OSError:
            if attempt == 9:
                raise
            time.sleep(5)
    receipt.update(chunks=rows, elapsed_seconds=time.monotonic() - started)
    args.out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt), flush=True)
    if receipt["returncode"]:
        raise SystemExit(receipt["returncode"])


if __name__ == "__main__":
    main()
