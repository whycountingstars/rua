import argparse
import concurrent.futures
import hashlib
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run
from stream_fast4b_chunks import CHUNK, SHA, SIZE


def upload(index, project):
    start = index * CHUNK
    end = min(SIZE, start + CHUNK) - 1
    path = project / "runs/B_fast_assets_20261212_v3/checkpoint/chunks/FastRUA-4B-SFT"
    data = (path / f"{start:012d}_{end:012d}.bin").read_bytes()
    if len(data) != end - start + 1:
        raise ValueError("source_chunk_size")
    digest = hashlib.sha256(data).hexdigest()
    remote = REMOTE_CODE + f"/overnight_20261212/fast4b_upload_parts/{index:04d}.bin"
    script = f"""import hashlib,pathlib,sys
p=pathlib.Path({remote!r});expected={digest!r}
if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==expected:
 print('cached',flush=True);sys.exit(0)
print('ready',flush=True)
data=sys.stdin.buffer.read({len(data)})
if len(data)!={len(data)} or hashlib.sha256(data).hexdigest()!=expected:
 raise ValueError('chunk_integrity')
temporary=p.with_suffix('.bounded.part');temporary.write_bytes(data);temporary.replace(p)
print('verified',flush=True)
"""
    started = time.monotonic()
    with node_connection("207") as client:
        client.get_transport().set_keepalive(15)
        stdin, stdout, stderr = client.exec_command(
            "python3 -c " + shlex.quote(script), timeout=180
        )
        handshake = stdout.readline().strip()
        if handshake == "ready":
            for offset in range(0, len(data), 1024 * 1024):
                stdin.channel.sendall(data[offset : offset + 1024 * 1024])
        elif handshake != "cached":
            raise RuntimeError("unexpected_handshake")
        stdin.channel.shutdown_write()
        response, error = stdout.read().decode(), stderr.read().decode()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error)
    return dict(
        index=index,
        bytes=len(data),
        sha256=digest,
        handshake=handshake,
        response=response,
        seconds=time.monotonic() - started,
    )


def assemble():
    script = f"""import hashlib,json,pathlib
r=pathlib.Path({REMOTE_CODE!r})/'overnight_20261212'
target=r/'Fast-RUA-4B-SFT/model.safetensors'
target.parent.mkdir(exist_ok=True)
temporary=target.with_suffix('.bounded.joining');digest=hashlib.sha256()
with temporary.open('wb') as output:
 for index in range({(SIZE + CHUNK - 1) // CHUNK}):
  data=(r/'fast4b_upload_parts'/f'{{index:04d}}.bin').read_bytes()
  output.write(data);digest.update(data)
if temporary.stat().st_size!={SIZE} or digest.hexdigest()!={SHA!r}:
 raise ValueError('whole_weight_sha_mismatch')
if target.exists():
 other=hashlib.sha256()
 with target.open('rb') as handle:
  while block:=handle.read(8388608):other.update(block)
 if other.hexdigest()!={SHA!r}:raise ValueError('refuse_different_existing_weight')
else:temporary.rename(target)
receipt={{'weight':str(target),'bytes':target.stat().st_size,'sha256':digest.hexdigest(),'verified':True}}
(r/'fast4b_uploaded_verified.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", script)
    if receipt["returncode"]:
        raise RuntimeError(receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=int)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[4]
    output = project / "runs/A_robot_campaign_20261212_v1/fast4b_bounded_v3"
    output.mkdir(exist_ok=True)
    if args.index is not None:
        if not 0 <= args.index < (SIZE + CHUNK - 1) // CHUNK:
            raise ValueError("invalid_chunk_index")
        row = upload(args.index, project)
        (output / f"chunk_{args.index:04d}.json").write_text(json.dumps(row, indent=2))
        print(json.dumps(row), flush=True)
        return
    started = time.monotonic()

    def bounded(index):
        receipt = output / f"chunk_{index:04d}.json"
        if receipt.is_file():
            return json.loads(receipt.read_bytes())
        for attempt in range(30):
            with (output / f"chunk_{index:04d}_attempt{attempt:02d}.log").open("w") as log:
                try:
                    code = subprocess.run(
                        [
                            sys.executable,
                            "-W",
                            "ignore",
                            "-X",
                            "utf8",
                            __file__,
                            "--index",
                            str(index),
                        ],
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=300,
                    ).returncode
                except subprocess.TimeoutExpired:
                    code = 124
            print(
                json.dumps(
                    dict(
                        index=index,
                        attempt=attempt,
                        returncode=code,
                        elapsed=time.monotonic() - started,
                    )
                ),
                flush=True,
            )
            if code == 0:
                return json.loads(receipt.read_bytes())
            time.sleep(min(15, 2 * (attempt + 1)))
        raise RuntimeError("bounded_chunk_retries_exhausted:" + str(index))

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(bounded, range((SIZE + CHUNK - 1) // CHUNK)))
    (output / "all_chunks.json").write_text(json.dumps(rows, indent=2))
    for attempt in range(10):
        try:
            result = assemble()
            (output / "whole_verified.json").write_text(json.dumps(result, indent=2))
            print(json.dumps(result), flush=True)
            break
        except Exception as error:
            print(
                json.dumps(dict(assembly_attempt=attempt, error=type(error).__name__)), flush=True
            )
            if attempt == 9:
                raise
            time.sleep(5)


if __name__ == "__main__":
    main()
