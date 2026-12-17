import hashlib
import json
import shlex
import time
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    project = Path(__file__).resolve().parents[4]
    source = project / "runs/b8_wheels_20261204/robosuite-1.5.2-py3-none-any.whl"
    out = project / "runs/A_robot_campaign_20261212_v1"
    root = REMOTE_CODE + "/overnight_20261212"
    expected = "b9e02df55de8949739de6ba1d196d2ba59cf33c51a76efcfbe5c2f73cdcf99ce"
    body = source.read_bytes()
    if hashlib.sha256(body).hexdigest() != expected:
        raise ValueError("source_wheel_integrity")
    parts = []
    for index, first in enumerate(range(0, len(body), 8 * 1024 * 1024)):
        block = body[first : first + 8 * 1024 * 1024]
        digest = hashlib.sha256(block).hexdigest()
        target = root + f"/robosuite_upload_parts/{index:04d}.bin"
        script = f"""import hashlib,pathlib,sys
p=pathlib.Path({target!r});p.parent.mkdir(parents=True,exist_ok=True)
if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()=={digest!r}:
 print('cached',flush=True);sys.exit(0)
print('ready',flush=True)
data=sys.stdin.buffer.read({len(block)})
if len(data)!={len(block)} or hashlib.sha256(data).hexdigest()!={digest!r}:
 raise ValueError('chunk_integrity')
p.with_suffix('.part').write_bytes(data);p.with_suffix('.part').replace(p)
print('verified',flush=True)
"""
        for attempt in range(30):
            try:
                with node_connection("207") as client:
                    stdin, stdout, stderr = client.exec_command(
                        "python3 -c " + shlex.quote(script), timeout=120
                    )
                    state = stdout.readline().strip()
                    if state == "ready":
                        stdin.channel.sendall(block)
                    elif state != "cached":
                        raise RuntimeError("invalid_upload_handshake")
                    stdin.channel.shutdown_write()
                    result, error = stdout.read().decode(), stderr.read().decode()
                    if stdout.channel.recv_exit_status():
                        raise RuntimeError(error)
                break
            except Exception as exc:
                print(
                    json.dumps(dict(index=index, attempt=attempt, error=type(exc).__name__)),
                    flush=True,
                )
                if attempt == 29:
                    raise
                time.sleep(min(20, 2 * (attempt + 1)))
        parts.append(dict(index=index, bytes=len(block), sha256=digest, response=state + result))
        (out / "robosuite_upload_progress.json").write_text(
            json.dumps(parts, indent=2), encoding="utf-8"
        )
        print(json.dumps(parts[-1]), flush=True)
    final = f"""import hashlib,json,pathlib,zipfile
root=pathlib.Path({root!r})
parts=sorted((root/'robosuite_upload_parts').glob('*.bin'))
p=root/{source.name!r}
with p.open('wb') as handle:
 for part in parts:handle.write(part.read_bytes())
if p.stat().st_size!={len(body)} or hashlib.sha256(p.read_bytes()).hexdigest()!={expected!r}:
 raise ValueError('whole_wheel_integrity')
overlay=root/'fast_sim_overlay_v2';overlay.mkdir(exist_ok=False)
with zipfile.ZipFile(p) as archive:
 for item in archive.infolist():
  if not (overlay/item.filename).resolve().is_relative_to(overlay.resolve()):
   raise ValueError('unsafe_member')
 archive.extractall(overlay)
receipt={{'status':'passed','overlay':str(overlay),'sha256':{expected!r},'bytes':p.stat().st_size}}
(root/'fast_sim_overlay_build_v2.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", final)
    (out / "fast_sim_overlay_build_v2.receipt.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    print(json.dumps(receipt), flush=True)
    if receipt["returncode"]:
        raise SystemExit(receipt["returncode"])


if __name__ == "__main__":
    main()
