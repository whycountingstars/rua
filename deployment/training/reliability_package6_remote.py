import argparse
import hashlib
import json
import shlex
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reliability_remote import BASE, PYTHON, execute

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="204")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--action",
        choices=["resources", "bootstrap", "start", "status", "fetch", "evaluate", "crossview"],
        default="resources",
    )
    parser.add_argument("--pci")
    parser.add_argument("--sources-only", action="store_true")
    parser.add_argument("--training", default="A_dense_20261204_r1_launch3")
    parser.add_argument("--job", default="A_dense_20261204_r1")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    code = f"""
import json,pathlib,subprocess
for argv in [['nvidia-smi','--query-gpu=index,pci.bus_id,uuid,memory.used','--format=csv'],
 ['nvidia-smi','--query-compute-apps=pid,gpu_uuid,used_gpu_memory','--format=csv']]:
 p=subprocess.run(argv,capture_output=True,text=True,timeout=15)
 print(json.dumps(dict(argv=argv,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr)),flush=True)
for name in ['data_r2/manifest.jsonl','A_reliability_20261203_r2/selected.pt','deps/ultralytics']:
 p=pathlib.Path({BASE!r})/name
 print(json.dumps(dict(path=str(p),exists=p.exists())),flush=True)
import torch
print(json.dumps(dict(torch=torch.__version__,cuda=torch.cuda.is_available(),devices=torch.cuda.device_count())),flush=True)
for i in range(torch.cuda.device_count()):
 p=torch.cuda.get_device_properties(i)
 print(json.dumps(dict(index=i,name=p.name,uuid=str(getattr(p,'uuid',None)))),flush=True)
for argv in [['tmux','list-sessions'],['ps','-u','wangxiaoyu','-o','pid,args']]:
 p=subprocess.run(argv,capture_output=True,text=True,timeout=15)
 lines=p.stdout.splitlines()
 if argv[0]=='ps':lines=[line for line in lines if 'A_dense_20261204' in line]
 print(json.dumps(dict(command=argv,exit_code=p.returncode,output=lines,stderr=p.stderr)),flush=True)
"""
    if not args.job.startswith("A_dense_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid job")
    target = BASE + "/package6_code"
    job = BASE + "/" + args.job
    env = (
        f"env PYTHONPATH={target}:{BASE}/deps YOLO_CONFIG_DIR={BASE}/settings "
        "OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4"
    )
    with node_connection(args.node) as node:
        if args.action == "resources":
            result = execute(node, "timeout 55 " + PYTHON + " -u -", code, seconds=65)
        elif args.action == "bootstrap":
            execute(node, "mkdir -p " + target)
            sources = [
                "dense_locator.py",
                "dense_locator_run.py",
                "reliability_score.py",
                "dense_device_guard.py",
            ]
            checks = {}
            with node.open_sftp() as sftp:
                sftp.get_channel().settimeout(30)
                for name in sources:
                    content = (ROOT / "deployment/training" / name).read_bytes()
                    checks[name] = hashlib.sha256(content).hexdigest()
                    with sftp.open(target + "/" + name, "wb") as handle:
                        handle.write(content)
            local_weights = args.out / "lraspp_mobilenet_v3_large-d234d4ea.pth"
            if local_weights.exists() and not args.sources_only:
                node.get_transport().set_keepalive(5)
                parts = [
                    local_weights.read_bytes()[i : i + 524288]
                    for i in range(0, local_weights.stat().st_size, 524288)
                ]

                def upload(part):
                    index, content = part
                    with node.open_sftp() as sftp:
                        sftp.get_channel().settimeout(30)
                        with sftp.open(target + f"/pretrained_part{index:03}", "wb") as handle:
                            handle.write(content)

                with ThreadPoolExecutor(max_workers=3) as pool:
                    list(pool.map(upload, enumerate(parts)))
                assembled = execute(
                    node,
                    "python3 -u -",
                    f"""
import pathlib,hashlib
root=pathlib.Path({target!r})
parts=[(root/f'pretrained_part{{i:03}}').read_bytes() for i in range({len(parts)})]
content=b''.join(parts)
expected='d234d4eae9d55d5f76de18b77cf0dc62c66fe5c5482758209d00f950c92bb280'
assert hashlib.sha256(content).hexdigest()==expected
(root/'lraspp_mobilenet_v3_large-d234d4ea.pth').write_bytes(content)
print('PRETRAINED_SHA_VERIFIED',flush=True)
""",
                    seconds=30,
                )
                if assembled["exit_code"] != 0:
                    raise ValueError("Pretrained assembly failed")
            script = f"""
import pathlib,hashlib,json,urllib.request,torch
torch.set_num_threads(4)
root=pathlib.Path({target!r})
for name,digest in {checks!r}.items():
 assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
p=root/'lraspp_mobilenet_v3_large-d234d4ea.pth'
if not p.exists():
 url='https://download.pytorch.org/models/lraspp_mobilenet_v3_large-d234d4ea.pth'
 with urllib.request.urlopen(url,timeout=40) as source,p.with_suffix('.partial').open('wb') as dst:
  while block:=source.read(262144): dst.write(block)
 p.with_suffix('.partial').rename(p)
digest=hashlib.sha256(p.read_bytes()).hexdigest()
assert digest.startswith('d234d4ea')
from dense_locator import DenseLocator
m=DenseLocator(20,p).eval()
with torch.inference_mode(): y=m(torch.zeros(1,3,64,96))
assert tuple(y.shape)==(1,21,64,96)
report=dict(pretrained_sha256=digest,parameters=sum(v.numel() for v in m.parameters()),
 output=list(y.shape),sources={checks!r})
(root/'bootstrap.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
"""
            result = execute(node, env + " timeout 150 " + PYTHON + " -u -", script, seconds=160)
        elif args.action == "start":
            if not args.pci:
                parser.error("--pci required")
            guard = (
                f"{PYTHON} -u {target}/dense_device_guard.py --pci {shlex.quote(args.pci)} "
                f"--out {job}_device.json --program {target}/dense_locator_run.py -- "
                f"--data {BASE}/data_r2 "
                f"--pretrained {target}/lraspp_mobilenet_v3_large-d234d4ea.pth "
                f"--out {job} --epochs 20"
            )
            command = (
                env + " timeout --kill-after=15 3600 " + guard + " > " + job + ".console.log 2>&1"
            )
            script = f"""set -eu
test ! -e {job}
test ! -e {job}.console.log
tmux new-session -d -s rua-{args.job} {shlex.quote("bash -c " + shlex.quote(command))}
"""
            result = execute(node, "bash -s", script, seconds=30)
        elif args.action == "status":
            script = f"""
import pathlib,json,subprocess
root=pathlib.Path({job!r})
paths=[pathlib.Path({job + ".console.log"!r}),pathlib.Path({job + "_device.json"!r}),
 root/'selection.json',root/'result.json',root/'complete.json']
for p in paths:
 if p.exists():
  text=p.read_text()
  if p.name=='selection.json':
   r=json.loads(text)
   print(p.name,json.dumps(dict(epoch=r['epoch'],threshold=r['threshold'],
    modes={{k:dict(hits=v['all']['hits'],total=v['all']['visible_queries'],
      wrist=v['all']['breakdown']['camera']['robot0_eye_in_hand']['hits'],
      primary=v['primary']['hits']) for k,v in r['modes'].items()}})),flush=True)
  elif p.name.endswith('.console.log'):
   events=[s for s in text.splitlines() if (s.startswith('{{"epoch"') and '"validation"' not in s)
    or s.startswith(('EVALUATED','SEMANTICS','{{"stage"'))]
   print(p.name,'\\n'.join(events[-3:]),flush=True)
   if 'Traceback' in text:print(text[-3000:],flush=True)
  else:print(p.name,text[-2500:],flush=True)
for folder in ['dense','yolo']:
 p=root/folder/'test_detections.jsonl'
 if p.exists():print(folder,'prediction_lines',len(p.read_text().splitlines()),flush=True)
 p=root/folder/'result.json'
 if p.exists():
  r=json.loads(p.read_text())
  print(folder,'scores',json.dumps({{mode:dict(hits=v['all']['hits'],total=v['all']['visible_queries'],
   wrist=v['all']['breakdown']['camera']['robot0_eye_in_hand']['hits'],
   wrist_total=v['all']['breakdown']['camera']['robot0_eye_in_hand']['visible_queries'],
   primary=v['primary']['hits'],primary_total=v['primary']['visible_queries'],
   false_visible=v['false_visible'],zero_visible=v['zero_visible_queries'])
   for mode,v in r['modes'].items()}}),flush=True)
print(subprocess.run(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used','--format=csv'],capture_output=True,text=True,timeout=15).stdout)
"""
            result = execute(node, "timeout 30 python3 -u -", script, seconds=40)
        elif args.action in ["evaluate", "crossview"]:
            if not args.pci:
                parser.error("--pci required")
            evaluation = BASE + (
                "/package6_evaluation_code"
                if args.action == "evaluate"
                else "/package6_crossview_code"
            )
            execute(node, "mkdir -p " + evaluation)
            names = [
                "dense_locator.py",
                "dense_locator_evaluate.py",
                "dense_locator_pair.py",
                "dense_device_guard.py",
                "reliability_score.py",
                "reliability_run.py",
            ]
            if args.action == "crossview":
                names.append("crossview_predict.py")
            checks = {}
            with node.open_sftp() as sftp:
                sftp.get_channel().settimeout(30)
                for name in names:
                    content = (ROOT / "deployment/training" / name).read_bytes()
                    checks[name] = hashlib.sha256(content).hexdigest()
                    with sftp.open(evaluation + "/" + name, "wb") as handle:
                        handle.write(content)
            verification = execute(
                node,
                "python3 -u -",
                f"""
import pathlib,hashlib,json
root=pathlib.Path({evaluation!r})
for name,digest in {checks!r}.items():
 assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
(root/'sources.json').write_text(json.dumps({checks!r},indent=2))
""",
                seconds=30,
            )
            if verification["exit_code"]:
                raise ValueError("Evaluation source verification failed")
            if args.action == "evaluate":
                program = "dense_locator_pair.py"
                trailing = (
                    f"--data {BASE}/data_package6_layouts --training {BASE}/{args.training} "
                    f"--baseline {BASE}/A_reliability_20261203_r2/selected.pt --out {job}"
                )
            else:
                program = "crossview_predict.py"
                trailing = (
                    f"--data {BASE}/data_r2 "
                    f"--weights {BASE}/A_reliability_20261203_r2/selected.pt --out {job}"
                )
            command = (
                f"env PYTHONPATH={evaluation}:{BASE}/deps YOLO_CONFIG_DIR={BASE}/settings "
                "OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 "
                f"timeout --kill-after=15 2400 {PYTHON} -u {evaluation}/dense_device_guard.py "
                f"--pci {shlex.quote(args.pci)} --out {job}_device.json "
                f"--program {evaluation}/{program} -- {trailing} > {job}.console.log 2>&1"
            )
            result = execute(
                node,
                "bash -s",
                f"""set -eu
test ! -e {job}
test ! -e {job}.console.log
tmux new-session -d -s rua-{args.job} {shlex.quote("bash -c " + shlex.quote(command))}
""",
                seconds=30,
            )
        else:
            files = {}
            with node.open_sftp() as sftp:
                sftp.get_channel().settimeout(40)
                directories = [(job, ""), (target, "code_")]
                if "pair" in args.job:
                    directories += [(job + "/dense", "dense_"), (job + "/yolo", "yolo_")]
                for folder, prefix in directories:
                    for item in sftp.listdir_attr(folder):
                        if item.filename.endswith((".json", ".jsonl", ".npz")):
                            with sftp.open(folder + "/" + item.filename, "rb") as handle:
                                content = handle.read()
                            (args.out / (prefix + item.filename)).write_bytes(content)
                            files[prefix + item.filename] = hashlib.sha256(content).hexdigest()
            result = dict(downloaded_files=files)
    (args.out / f"{args.action}_{args.node}_{time.time_ns()}.json").write_text(
        json.dumps(result, indent=2)
    )
    if result.get("exit_code") not in (None, 0):
        raise SystemExit(result["exit_code"])


if __name__ == "__main__":
    main()
