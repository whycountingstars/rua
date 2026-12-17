import argparse
import json
import sys
from pathlib import Path

from reliability_remote import BASE, PYTHON, execute

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    parser.add_argument("--source-job", default="A_reliability_20261203_r1_launch2")
    parser.add_argument("--terminal", action="store_true")
    parser.add_argument("--last", action="store_true")
    parser.add_argument("--stop-qualified-training", action="store_true")
    args = parser.parse_args()
    for value in [args.job, args.source_job]:
        assert value.startswith("A_reliability_") and value.replace("_", "").isalnum()
    local = ROOT / "runs" / (args.job + "_remote")
    local.mkdir(exist_ok=True)
    with node_connection("207") as node:
        with node.open_sftp() as sftp:
            for name in [
                "reliability_validate_snapshot.py",
                "reliability_terminal.py",
                "reliability_run.py",
                "reliability_score.py",
            ]:
                source = ROOT / "deployment/training" / name
                sftp.put(str(source), BASE + "/" + name)
        code = f"""
import json,pathlib,subprocess,os,signal
base=pathlib.Path({BASE!r});source=base/{args.source_job!r}
gpu=(source/'gpu_uuid.txt').read_text()
if {args.stop_qualified_training!r}:
 validations=[]
 for p in base.glob('A_reliability_*snapshot*/validation_selection.json'):
  r=json.loads(p.read_text())
  if r.get('qualifies_for_early_stop'):validations.append((p,r))
 assert validations,'No qualifying validation snapshot'
 qualified_path,r=sorted(validations,key=lambda pair:pair[0].stat().st_mtime)[-1]
 old_snapshot=qualified_path.parent/'snapshot.pt'
 import hashlib
 assert hashlib.sha256(old_snapshot.read_bytes()).hexdigest()==r['checkpoint_sha256']
 matching=[]
 for p in pathlib.Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   if p.stat().st_uid!=os.getuid():continue
   argv=[a.decode(errors='replace') for a in (p/'cmdline').read_bytes().split(b'\\0')]
  except OSError:continue
  program=str(base/'reliability_run.py')
  if program in argv and '--out' in argv and argv[argv.index('--out')+1]==str(source):
   matching.append(int(p.name))
 children=set()
 while True:
  new=set()
  for p in pathlib.Path('/proc').iterdir():
   if not p.name.isdigit() or int(p.name) in children:continue
   try:
    if p.stat().st_uid!=os.getuid():continue
    ppid=int((p/'stat').read_text().rsplit(')',1)[1].split()[1])
   except (OSError,ValueError,IndexError):continue
   if ppid in set(matching)|children:new.add(int(p.name))
  if not new:break
  children|=new
 for pid in sorted(children)+matching:
  try:os.kill(pid,signal.SIGTERM)
  except ProcessLookupError:pass
 target=base/{args.job!r};target.mkdir(exist_ok=False)
 import shutil
 shutil.copyfile(old_snapshot,target/'snapshot.pt')
 shutil.copyfile(qualified_path,target/'validation_selection.json')
 print(json.dumps({{'stopped_exact_A_processes':matching,'stopped_own_children':sorted(children),'qualified_snapshot':str(qualified_path),'snapshot_sha256':r['checkpoint_sha256']}}),flush=True)
 command=[{PYTHON!r},'-u',str(base/'reliability_terminal.py'),'--data',str(base/'data'),'--out',str(target)]
else:
 command=[{PYTHON!r},'-u',str(base/'reliability_validate_snapshot.py'),'--training',str(source),'--data',str(base/'data'),'--out',str(base/{args.job!r})]
 if {args.last!r}:command.append('--last')
env={{**os.environ,'CUDA_VISIBLE_DEVICES':gpu,'PYTHONPATH':str(base/'deps'),'YOLO_CONFIG_DIR':str(base/'settings'),'OMP_NUM_THREADS':'4','OPENBLAS_NUM_THREADS':'4'}}
log=base/({args.job!r}+'.console.log')
with log.open('w') as handle:
 p=subprocess.Popen(['timeout','--kill-after=20','300']+command,env=env,stdout=handle,stderr=subprocess.STDOUT,start_new_session=True)
print(json.dumps({{'pid':p.pid,'job':{args.job!r},'terminal':{args.stop_qualified_training!r}}}),flush=True)
"""
        result = execute(node, "timeout 40 python3 -u -", code, seconds=50)
        (local / "launch.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
