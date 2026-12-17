import base64
import io
import shlex
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402

SCRIPT = """
import base64,io,tarfile
from pathlib import Path
root=Path('/home/wangxiaoyu/rua/logs')
buffer=io.BytesIO()
with tarfile.open(fileobj=buffer,mode='w:gz') as archive:
 for name in ['B_20261203','B_20261203_r2','B_20261203_r3','B_performance_20261203']:
  for p in sorted((root/name).iterdir()):
   if p.is_file() and p.suffix in ['.json','.jsonl','.log','.csv']:
    archive.add(p,arcname=name+'/'+p.name)
 for name in ['B_perf_console_20261203.log','B_visual_console_20261203.log']:
  p=root/name
  if p.exists(): archive.add(p,arcname=name)
print(base64.b64encode(buffer.getvalue()).decode())
"""


def main():
    with node_connection("207") as node:
        _, stdout, stderr = node.exec_command("python3 -c " + shlex.quote(SCRIPT), timeout=60)
        payload = stdout.read()
        errors = stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(errors.decode())
    raw = base64.b64decode(payload, validate=False)
    out = ROOT / "deployment/records/B_fastcollect_20261203"
    out.mkdir(exist_ok=False)
    (out / "evidence.tar.gz").write_bytes(raw)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        for member in archive.getmembers():
            target = out / member.name
            if not target.resolve().is_relative_to(out.resolve()) or not member.isfile():
                raise ValueError("Unexpected archive member")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    print(out)


if __name__ == "__main__":
    main()
