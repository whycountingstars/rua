import argparse
import base64
import hashlib
import io
import json
import shlex
import tarfile
from pathlib import Path

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection, stream_command


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["stage", "start", "status", "fetch"])
    parser.add_argument("--job", default="B3_latency_protocol_20261203")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--expected-pci", default="auto")
    args = parser.parse_args()
    if not args.job.startswith("B3_") or not args.job.replace("_", "").isalnum():
        parser.error("Expected B3 identifier")
    if args.expected_pci not in {"auto", "05", "09", "84", "85", "89"}:
        parser.error("Expected B candidate PCI excluding A reserved 88")
    remote = REMOTE + "/worker_b3"
    run = REMOTE + "/logs/" + args.job
    with node_connection("207") as node:
        keepalive(node)
        if args.action == "stage":
            stream_command(node, "mkdir -p " + remote)
            with node.open_sftp() as sftp:
                for name in ["b3_latency.py"]:
                    sftp.put(str(ROOT / "deployment/worker_b" / name), remote + "/" + name)
            payload = ROOT / "runs/B3_plan_20261203/payload.json.gz"
            raw = base64.b64encode(payload.read_bytes())
            digest = hashlib.sha256(payload.read_bytes()).hexdigest()
            script = (
                "import base64,sys,hashlib,gzip;from pathlib import Path; "
                "raw=base64.b64decode(sys.stdin.read()); "
                f"assert hashlib.sha256(raw).hexdigest()=={digest!r}; gzip.decompress(raw); "
                f"Path({remote + '/payload.json.gz'!r}).write_bytes(raw);"
                "print('B3_PAYLOAD_VERIFIED')"
            )
            stdin, stdout, stderr = node.exec_command(
                PYTHON + " -c " + shlex.quote(script), timeout=120
            )
            stdin.channel.sendall(raw)
            stdin.channel.shutdown_write()
            response = stdout.read().decode()
            error = stderr.read().decode()
            if stdout.channel.recv_exit_status():
                raise RuntimeError(error)
            print(response)
            return 0
        if args.action == "start":
            command = (
                f"env CUDA_VISIBLE_DEVICES=__B_GPU__ OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
                "MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false "
                f"timeout --signal=TERM --kill-after=20s 1800 {PYTHON} -u "
                f"{remote}/b3_latency.py --payload {remote}/payload.json.gz --out {run}/output "
                f"> {run}/console.log 2>&1"
            )
            script = f"""set -eu
python3 - <<'PY'
import subprocess,json
from pathlib import Path
run=Path({run!r})
assert not run.exists(),'Output exists'
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used','--format=csv,noheader,nounits'],text=True)
gpu=[r.split(',') for r in rows.splitlines()]
allowed={{'05','09','84','85','89'}} if {args.expected_pci!r}=='auto' else {{{args.expected_pci!r}}}
available=[r for r in gpu if r[1].strip().split(':')[1] in allowed and int(r[2])<128]
assert available,'No idle B GPU excluding reserved A PCI88'
selected=available[0]
command={command!r}.replace('__B_GPU__',selected[0].strip())
run.mkdir()
(run/'gpu_selection.json').write_text(json.dumps(dict(index=int(selected[0]),pci=selected[1].strip(),memory_before_mib=int(selected[2]),A_reserved_pci='88')))
subprocess.run(['tmux','new-session','-d','-s','rua-{args.job}',command],check=True)
print('B3_STARTED',selected)
PY
"""
            return stream_command(node, "bash -s", script)
        if args.action == "status":
            return stream_command(
                node,
                f"tail -n 5 {run}/console.log; "
                "nvidia-smi --query-gpu=index,pci.bus_id,memory.used,utilization.gpu --format=csv",
            )
        if not args.out:
            parser.error("fetch requires --out")
        script = (
            "import base64,io,tarfile,json;from pathlib import Path; "
            f"r=Path({run + '/output'!r}); "
            "c=json.loads((r/'complete.json').read_text()); "
            "assert c['all_requests_complete'] and c['requests']==c['expected']==48; "
            "b=io.BytesIO();a=tarfile.open(fileobj=b,mode='w:gz'); "
            "[a.add(p,arcname=p.name) for p in r.iterdir() if p.is_file()]; "
            "[a.add(r.parent/n,arcname=n) for n in ['console.log','gpu_selection.json']]; "
            "a.close(); "
            "print(base64.b64encode(b.getvalue()).decode())"
        )
        _, stdout, stderr = node.exec_command("python3 -c " + shlex.quote(script), timeout=60)
        raw = stdout.read()
        error = stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error.decode())
        payload = base64.b64decode(raw)
        args.out.mkdir(exist_ok=False)
        (args.out / "evidence.tar.gz").write_bytes(payload)
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
            for member in archive.getmembers():
                target = args.out / member.name
                if not member.isfile() or not target.resolve().is_relative_to(args.out.resolve()):
                    raise ValueError("Bad archive member")
                target.write_bytes(archive.extractfile(member).read())
        print(json.dumps(dict(fetched=str(args.out))))


if __name__ == "__main__":
    raise SystemExit(main())
