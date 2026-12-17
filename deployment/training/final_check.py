import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="207")
    parser.add_argument("--job", default="A_locator_20261203_r1")
    args = parser.parse_args()
    if not args.job.startswith("A_locator_") or not args.job.replace("_", "").isalnum():
        parser.error("Invalid job id")
    out = ROOT / "runs" / (args.job + "_results")
    with node_connection(args.node) as node:
        script = """
import pathlib,os,json,subprocess,hashlib
job=JOB
ours=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  args=(p/'cmdline').read_bytes().split(b'\\0')
 except OSError:continue
 text=[a.decode(errors='replace') for a in args]
 if '/home/wangxiaoyu/rua/training_a/train_pilot.py' in text and any(job in a for a in text):
  ours.append({'pid':int(p.name),'argv':text})
print(json.dumps({'job':job,'matching_processes':ours}))
print(subprocess.run(['tmux','has-session','-t','rua-'+job],capture_output=True).returncode)
print(subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,name,memory.used,utilization.gpu','--format=csv'],text=True))
p=pathlib.Path('/home/wangxiaoyu/rua/checkpoints/coder4b')
files=[
 ('model.safetensors','400f08536d9a24b959713c7e2f680e5619033965845f0b41fa08ee4a7cc84124'),
 ('model-extra-00001.safetensors',
  'e5fc485d419f2c554169c1fc441f57a1a45a50673bdb4e41d3dd0261b21abe7c')
]
for name,expected in files:
 h=hashlib.sha256()
 with (p/name).open('rb') as f:
  while block:=f.read(16*1024*1024):h.update(block)
 print(json.dumps({'file':name,'sha256':h.hexdigest(),'expected_matches':h.hexdigest()==expected}))
 assert h.hexdigest()==expected
assert not ours
"""
        script = script.replace("JOB", repr(args.job))
        stdin, stdout, stderr = node.exec_command(
            "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -"
        )
        stdin.write(script)
        stdin.channel.shutdown_write()
        output = stdout.read().decode() + stderr.read().decode()
        status = stdout.channel.recv_exit_status()
        (out / "final_check.txt").write_text(output, encoding="utf-8")
        print(output)
        raise SystemExit(status)


if __name__ == "__main__":
    main()
