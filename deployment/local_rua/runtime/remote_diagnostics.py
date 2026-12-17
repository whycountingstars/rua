import json
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402

SCRIPT = """
import json,pathlib,subprocess
r={}
for name,args in {
 'services':['ps','-eo','pid,args'],
 'sim_paths':['ls','-ld','/mnt/conda/wangxiaoyu/rua/B8_sim/deps','/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO'],
}.items():
 p=subprocess.run(args,capture_output=True,text=True,timeout=10)
 lines=p.stdout.splitlines()
 if name=='services': lines=[x for x in lines if 'wangxiaoyu/rua' in x and 'python3 -u -' not in x]
 r[name]={'exit':p.returncode,'output':'\\n'.join(lines),'error':p.stderr}
for path in pathlib.Path('/home/wangxiaoyu/rua').glob('**/*20261209*'):
 if path.is_file() and path.suffix=='.jsonl' and path.stat().st_size<2000000:
  r[str(path)]=path.read_text()[-2500:]
print(json.dumps(r))
"""


def main():
    out = ROOT / "runs/A_online_resources_20261209/remote_diagnostics.json"
    with node_connection("207") as node:
        stdin, stdout, stderr = node.exec_command("timeout 45 python3 -u -", timeout=60)
        stdin.write(SCRIPT)
        stdin.channel.shutdown_write()
        value = dict(
            exit=stdout.channel.recv_exit_status(),
            stdout=stdout.read().decode(),
            stderr=stderr.read().decode(),
        )
    out.write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(json.dumps(value))


if __name__ == "__main__":
    main()
