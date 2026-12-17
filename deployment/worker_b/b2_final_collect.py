import base64
import io
import shlex
import tarfile

from b2_manage import ROOT, keepalive, node_connection

SCRIPT = """
import base64,io,tarfile
from pathlib import Path
root=Path('/home/wangxiaoyu/rua/logs')
buffer=io.BytesIO()
with tarfile.open(fileobj=buffer,mode='w:gz') as archive:
 for name in [
  'B2_coder_context_20261203','B2_coder_context_20261203_r2',
  'B2_coder_context_20261203_r3','B2_coder_ablation_20261203',
  'B2_coder_ablation_20261203_r2','B2_base_paired_20261203','B2_base_ablation_20261203']:
  folder=root/name
  if not folder.exists():continue
  for p in folder.iterdir():
   if p.is_file():archive.add(p,arcname=name+'/'+p.name)
print(base64.b64encode(buffer.getvalue()).decode())
"""


def main():
    with node_connection("207") as node:
        keepalive(node)
        _, stdout, stderr = node.exec_command("python3 -c " + shlex.quote(SCRIPT), timeout=60)
        raw = stdout.read()
        error = stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error.decode())
    payload = base64.b64decode(raw)
    out = ROOT / "deployment/records/B2_final_logs_20261203"
    out.mkdir(exist_ok=False)
    (out / "evidence.tar.gz").write_bytes(payload)
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        for member in archive.getmembers():
            target = out / member.name
            if not member.isfile() or not target.resolve().is_relative_to(out.resolve()):
                raise ValueError("Unexpected archive member")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    print(out)


if __name__ == "__main__":
    main()
