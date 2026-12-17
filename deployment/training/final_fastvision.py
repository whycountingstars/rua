import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    jobs = ["A_fastvision_20261203_r1_jpeg", "A_fastvision_20261203_r2_fused_r2"]
    remote_code = """
import pathlib,json,subprocess,hashlib,os
root=pathlib.Path('/home/wangxiaoyu/rua')
jobs=JOBS
matching=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  argv=[a.decode(errors='replace') for a in (p/'cmdline').read_bytes().split(b'\\0')]
 except OSError:continue
 programs=[str(root/'training_a_latency'/name) for name in
  ['fastvision_run.py','fastvision_fused_run.py']]
 if any(a in argv for a in programs):matching.append({'pid':p.name,'argv':argv})
print(json.dumps({'matching_A_processes':matching}))
assert not matching
for job in jobs:
 out=root/'logs'/job/'output'
 print(json.dumps({'job':job,'tmux_has_session':subprocess.run(['tmux','has-session','-t','rua-'+job],capture_output=True).returncode}))
 print(json.dumps({'job':job,'head_sha256':hashlib.sha256((out/'head_final.pt').read_bytes()).hexdigest()}))
files=[('model.safetensors',
 '400f08536d9a24b959713c7e2f680e5619033965845f0b41fa08ee4a7cc84124'),
 ('model-extra-00001.safetensors',
 'e5fc485d419f2c554169c1fc441f57a1a45a50673bdb4e41d3dd0261b21abe7c')]
for name,expected in files:
 h=hashlib.sha256()
 with (root/'checkpoints/coder4b'/name).open('rb') as f:
  while block:=f.read(16*1024*1024):h.update(block)
 print(json.dumps({'base_file':name,'sha256':h.hexdigest(),'expected_matches':h.hexdigest()==expected}))
 assert h.hexdigest()==expected
print(subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used,utilization.gpu','--format=csv'],text=True))
""".replace("JOBS", repr(jobs))
    with node_connection("207") as node:
        stdin, stdout, stderr = node.exec_command(
            "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -"
        )
        stdin.write(remote_code)
        stdin.channel.shutdown_write()
        output = stdout.read().decode() + stderr.read().decode()
        status = stdout.channel.recv_exit_status()
        out = ROOT / "runs/A_fastvision_review_20261203_v1"
        (out / "final_remote.txt").write_text(output, encoding="utf-8")
        print(output)
        if status:
            raise SystemExit(status)
        with node.open_sftp() as sftp:
            for job in jobs:
                dest = ROOT / "runs" / (job + "_results") / "head_final.pt"
                source = "/home/wangxiaoyu/rua/logs/" + job + "/output/head_final.pt"
                total = sftp.stat(source).st_size
                offset = dest.stat().st_size if dest.exists() else 0
                with sftp.open(source, "rb") as src, dest.open("ab") as target:
                    src.seek(offset)
                    while offset < total:
                        block = src.read(min(65536, total - offset))
                        if not block:
                            raise RuntimeError("Incomplete head transfer")
                        target.write(block)
                        offset += len(block)
                result = json.loads((dest.parent / "result.json").read_text())
                actual = hashlib.sha256(dest.read_bytes()).hexdigest()
                assert actual == result["artifact_sha256"]
                print("HEAD_VERIFIED", job, actual, flush=True)


if __name__ == "__main__":
    main()
