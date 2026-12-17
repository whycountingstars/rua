import concurrent.futures
import contextlib
import hashlib
import json
import shlex
import threading
import time
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run

SIZE = 10350019328
SHA = "9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2"
CHUNK = 32 * 1024 * 1024


def main():
    project = Path(__file__).resolve().parents[4]
    output = project / "runs/A_robot_campaign_20261212_v1"
    chunks = project / "runs/B_fast_assets_20261212_v3/checkpoint/chunks/fast4b_weight"
    if not chunks.is_dir():
        names = list((chunks.parent).iterdir())
        if len(names) != 1:
            raise ValueError("ambiguous_B_weight_chunk_directory")
        chunks = names[0]
    remote = REMOTE_CODE + "/overnight_20261212/fast4b_upload_parts"
    lock = threading.Lock()
    receipts = []
    started = time.monotonic()
    deadline = started + 6 * 3600

    def worker(slot):
        with contextlib.ExitStack() as stack:
            client = None
            for index in range(slot, (SIZE + CHUNK - 1) // CHUNK, 4):
                first, last = index * CHUNK, min(SIZE, (index + 1) * CHUNK) - 1
                path = chunks / f"{first:012d}_{last:012d}.bin"
                while not path.is_file():
                    if time.monotonic() > deadline:
                        raise TimeoutError("B_complete_weight_chunk_not_ready")
                    time.sleep(3)
                body = path.read_bytes()
                if len(body) != last - first + 1:
                    raise ValueError("B_final_chunk_size_mismatch")
                digest = hashlib.sha256(body).hexdigest()
                target = remote + f"/{index:04d}.bin"
                script = f"""
import hashlib,pathlib,sys
p=pathlib.Path({target!r})
p.parent.mkdir(parents=True,exist_ok=True)
expected={digest!r}
if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==expected:
 print('cached',flush=True)
 sys.exit(0)
print('ready',flush=True)
b=sys.stdin.buffer.read({len(body)})
if len(b)!={len(body)} or hashlib.sha256(b).hexdigest()!=expected:
 raise ValueError('received_chunk_integrity')
partial=p.with_suffix('.part')
partial.write_bytes(b)
partial.replace(p)
print('verified',flush=True)
"""
                for attempt in range(30):
                    try:
                        if client is None or not client.get_transport().is_active():
                            client = stack.enter_context(node_connection("207"))
                            client.get_transport().set_keepalive(15)
                        stdin, stdout, stderr = client.exec_command(
                            "python3 -c " + shlex.quote(script), timeout=240
                        )
                        response = stdout.readline().strip()
                        if response != "cached":
                            if response != "ready":
                                raise RuntimeError("remote_chunk_receiver_not_ready")
                            for offset in range(0, len(body), 1024 * 1024):
                                stdin.channel.sendall(body[offset : offset + 1024 * 1024])
                        stdin.channel.shutdown_write()
                        rest, error = stdout.read().decode(), stderr.read().decode()
                        code = stdout.channel.recv_exit_status()
                        if code:
                            raise RuntimeError(dict(index=index, returncode=code, error=error))
                        break
                    except Exception as exc:
                        with lock:
                            with (output / "fast4b_upload_retries.jsonl").open(
                                "a", encoding="utf-8"
                            ) as log:
                                log.write(
                                    json.dumps(
                                        dict(index=index, attempt=attempt, error=type(exc).__name__)
                                    )
                                    + "\n"
                                )
                        if client is not None:
                            client.close()
                        client = None
                        if attempt == 29 or time.monotonic() > deadline:
                            raise
                        time.sleep(min(30, 2 * (attempt + 1)))
                row = dict(
                    index=index,
                    bytes=len(body),
                    sha256=digest,
                    cached=response == "cached",
                    seconds=time.monotonic() - started,
                    response=rest.strip(),
                )
                with lock:
                    receipts.append(row)
                    (output / "fast4b_chunk_upload_progress.json").write_text(
                        json.dumps(receipts, indent=2), encoding="utf-8"
                    )
                print(
                    json.dumps(
                        dict(
                            index=index,
                            completed_bytes=sum(x["bytes"] for x in receipts),
                            seconds=row["seconds"],
                        )
                    ),
                    flush=True,
                )

    with concurrent.futures.ThreadPoolExecutor(4) as executor:
        list(executor.map(worker, range(4)))
    script = f"""
import hashlib,json,pathlib
r=pathlib.Path({remote!r})
target=r.parent/'Fast-RUA-4B-SFT/model.safetensors'
target.parent.mkdir(exist_ok=True)
partial=target.with_suffix('.uploaded')
h=hashlib.sha256()
with partial.open('wb') as f:
 for i in range({(SIZE + CHUNK - 1) // CHUNK}):
  b=(r/f'{{i:04d}}.bin').read_bytes();f.write(b);h.update(b)
if partial.stat().st_size!={SIZE} or h.hexdigest()!={SHA!r}:
 raise ValueError('whole_uploaded_weight_sha_mismatch')
if target.exists():
 other=hashlib.sha256()
 with target.open('rb') as f:
  while b:=f.read(8388608):other.update(b)
 if other.hexdigest()!={SHA!r}:raise ValueError('existing_remote_weight_not_exact')
else:partial.rename(target)
receipt={{'weight':str(target),'sha256':h.hexdigest(),
         'bytes':target.stat().st_size,'verified':True}}
(r.parent/'fast4b_uploaded_verified.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", script)
    (output / "fast4b_chunk_upload_final.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    print(json.dumps(receipt), flush=True)
    if receipt["returncode"]:
        raise RuntimeError("whole_weight_assembly_failed")


if __name__ == "__main__":
    main()
