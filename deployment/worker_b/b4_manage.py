import argparse
import base64
import hashlib
import io
import json
import shlex
import tarfile
from pathlib import Path

from b2_manage import PYTHON, ROOT, keepalive, node_connection, stream_command

BASE = "/home/wangxiaoyu/rua/worker_b4"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=[
            "prepare", "stage", "probe", "cuda-probe", "audit-run", "start", "status", "fetch"
        ]
    )
    parser.add_argument("--job", default="B4_validation_scales_20261204")
    parser.add_argument("--pci", default="85")
    parser.add_argument("--node", choices=["200", "204", "207"], default="207")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not args.job.startswith("B4_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid B4 job")
    if len(args.pci) != 2 or any(c not in "0123456789ABCDEFabcdef" for c in args.pci):
        parser.error("Unexpected PCI")
    plan_path = ROOT / "runs/B4_plan_20261204/plan.json"
    run = BASE + "/" + args.job
    if args.action == "prepare":
        data = ROOT / "runs/A_reliability_20261203_r2_prepared_v2"
        manifest = data / "manifest.jsonl"
        frames = []
        for row in [json.loads(x) for x in manifest.read_text().splitlines()]:
            if row["split"] == "validation":
                frames.append({k: row[k] for k in [
                    "frame_id", "image", "image_sha256", "pixel_sha256"
                ]})
        plan = dict(
            schema="rua.B4.frozen_scales.v1", frames=frames,
            conditions=["full640", "full1024", "full1280", "full640_tiles640"],
            data="/home/wangxiaoyu/rua/reliability_a/data_r2",
            checkpoint="/home/wangxiaoyu/rua/reliability_a/A_reliability_20261203_r2/inference.pt",
            checkpoint_sha256="4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13",
            threshold=0.05, raw_confidence=0.01, inference_iou=0.7,
            crop_policy="4 fixed 60pct crops at corners plus full640, IoU class NMS .5",
            crop_edge_policy="Reject boxes within2px of internal crop boundaries",
            order="All4 conditions per frame, cyclic rotation by frame index",
            source_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
            selection="Validation only; no new test inference, no changed weights/threshold",
            scope="Node-local RGB decode/hash, segmentation, anchors and NMS; no planner/network",
            trial_count=len(frames) * 4, model_call_count=len(frames) * 8,
        )
        plan_path.parent.mkdir(exist_ok=False)
        plan_path.write_text(json.dumps(plan, indent=2))
        print(json.dumps(dict(plan=str(plan_path), frames=len(frames))))
        return
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action == "stage":
            stream_command(node, "mkdir -p " + BASE + " " + BASE + "/settings/Ultralytics")
            with node.open_sftp() as sftp:
                for path in [plan_path] + [
                    ROOT / "deployment/worker_b" / n
                    for n in ["b4_inference.py", "b4_geometry.py", "b4_cuda.py"]
                ]:
                    sftp.put(str(path), BASE + "/" + path.name)
                    script = (
                        "from pathlib import Path;import hashlib;assert hashlib.sha256("
                        f"Path({BASE + '/' + path.name!r}).read_bytes()).hexdigest()=="
                        f"{hashlib.sha256(path.read_bytes()).hexdigest()!r};print('SHA_OK')"
                    )
                    if stream_command(node, "python3 -c " + shlex.quote(script)):
                        raise ValueError("Staging integrity failure")
            return
        if args.action == "probe":
            stream_command(node,
                "nvidia-smi --query-gpu=index,pci.bus_id,uuid,memory.used --format=csv; "
                "nvidia-smi --query-compute-apps=pid,gpu_uuid,used_gpu_memory --format=csv; "
                "tmux list-sessions 2>&1 || true")
            return
        if args.action == "cuda-probe":
            code = """import torch,json,sys
from pathlib import Path
sys.path.insert(0,'/home/wangxiaoyu/rua/worker_b4')
from b4_cuda import pci_bus_id
devices=[]
for i in range(torch.cuda.device_count()):
 p=torch.cuda.get_device_properties(i)
 devices.append(dict(index=i,name=p.name,uuid=str(p.uuid),total=p.total_memory))
print(json.dumps(dict(cuda=torch.cuda.is_available(),devices=devices)))
for i in range(torch.cuda.device_count()):print('CUDA_PCI',i,pci_bus_id(i))
for name in ['plan.json','b4_inference.py']:
 print('B4_SOURCE',name,(Path('/home/wangxiaoyu/rua/worker_b4')/name).exists())
for name in ['data_r2/manifest.jsonl','A_reliability_20261203_r2/inference.pt']:
 print('A_READONLY',name,(Path('/home/wangxiaoyu/rua/reliability_a')/name).exists())
"""
            stream_command(node, "timeout 40 " + PYTHON + " -u -", code)
            return
        if args.action == "audit-run":
            code = f"""import json,hashlib,subprocess,os
from pathlib import Path
base=Path({BASE!r});run=Path({run!r})
evidence={{}}
for name in ['gpu_selection.json','output/cuda_binding.json','output/complete.json']:
 p=run/name
 evidence[name]=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),value=json.loads(p.read_text()))
for name in ['plan.json','b4_inference.py','b4_geometry.py','b4_cuda.py']:
 p=base/name
 evidence[name]=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest())
evidence['gpu']=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,uuid,memory.used,utilization.gpu','--format=csv'],text=True)
processes=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=(p/'cmdline').read_bytes().split(b'\\0')
 except (FileNotFoundError,PermissionError):continue
 scripts=[a.decode() for a in argv if a.endswith(b'.py') and b'/rua/' in a]
 if scripts:processes.append(dict(pid=p.name,scripts=scripts))
evidence['task_processes']=processes
print(json.dumps(evidence,indent=2))
"""
            if not args.out:
                parser.error("audit-run requires --out")
            if args.out.exists():
                raise FileExistsError(args.out)
            stdin, stdout, stderr = node.exec_command("python3 -", timeout=50)
            stdin.write(code)
            stdin.channel.shutdown_write()
            raw, error = stdout.read(), stderr.read()
            if stdout.channel.recv_exit_status():
                raise RuntimeError(error.decode())
            value = json.loads(raw)
            args.out.parent.mkdir(exist_ok=True, parents=True)
            args.out.write_text(json.dumps(value, indent=2))
            print(json.dumps(value, indent=2))
            return
        if args.action == "start":
            command = (
                "env CUDA_VISIBLE_DEVICES=__DEVICE__ "
                f"B4_EXPECTED_PCI={args.pci} "
                "PYTHONPATH=/home/wangxiaoyu/rua/reliability_a/deps "
                f"YOLO_CONFIG_DIR={BASE}/settings OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
                f"timeout --signal=TERM --kill-after=15s 900 {PYTHON} -u {BASE}/b4_inference.py "
                f"--plan {BASE}/plan.json --out {run}/output > {run}/console.log 2>&1"
            )
            script = f"""import subprocess,json
from pathlib import Path
run=Path({run!r})
assert not run.exists(),'Output exists'
raw=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,uuid,memory.used','--format=csv,noheader,nounits'],text=True)
rows=[r.split(',') for r in raw.splitlines()]
selected=[r for r in rows if r[1].strip().split(':')[1]=={args.pci!r} and int(r[3])<128]
assert len(selected)==1,'Expected PCI not idle/visible'
row=selected[0];uuid=row[2].strip()
assert uuid.startswith('GPU-')
device=uuid if uuid!='GPU-00000000-0000-0000-0000-000000000000' else row[0].strip()
run.mkdir()
(run/'gpu_selection.json').write_text(json.dumps(dict(index=row[0].strip(),pci=row[1].strip(),uuid=uuid,memory_before_mib=int(row[3]))))
command={command!r}.replace('__DEVICE__',device)
subprocess.run(['tmux','new-session','-d','-s',{('rua-' + args.job)!r},command],check=True)
print('B4_STARTED',row)
"""
            stream_command(node, "python3 -", script)
            return
        if args.action == "status":
            stream_command(
                node, f"tail -n 6 {run}/console.log; "
                f"test ! -f {run}/output/complete.json || cat {run}/output/complete.json"
            )
            return
        if not args.out:
            parser.error("fetch requires --out")
        script = (
            "import io,tarfile,base64,json;from pathlib import Path;"
            f"r=Path({run!r});c=json.loads((r/'output/complete.json').read_text());"
            "assert c['complete'] and c['trials']==c['expected'];"
            "b=io.BytesIO();a=tarfile.open(fileobj=b,mode='w:gz');"
            "[a.add(p,arcname=p.name) for p in (r/'output').iterdir() if p.is_file()];"
            "[a.add(r/n,arcname=n) for n in ['console.log','gpu_selection.json']];a.close();"
            "print(base64.b64encode(b.getvalue()).decode())"
        )
        _, stdout, stderr = node.exec_command("python3 -c " + shlex.quote(script), timeout=60)
        data, error = stdout.read(), stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error.decode())
        raw = base64.b64decode(data)
        args.out.mkdir(exist_ok=False)
        (args.out / "evidence.tar.gz").write_bytes(raw)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            for member in archive.getmembers():
                target = args.out / member.name
                if not member.isfile() or not target.resolve().is_relative_to(args.out.resolve()):
                    raise ValueError("Invalid archive")
                target.write_bytes(archive.extractfile(member).read())
        print("B4_FETCHED", args.out)


if __name__ == "__main__":
    main()
