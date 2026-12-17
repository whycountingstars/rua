import base64
import hashlib
import json
import shlex
import tarfile
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    project = Path(__file__).resolve().parents[4]
    package = (
        project / "runs/B_fast_libero_delivery_20261212_v1/B_fast_libero_route_20261212_v1.tar.gz"
    )
    if hashlib.sha256(package.read_bytes()).hexdigest() != (
        "a9c67252fc7856f67ab555a377ab87bf3798e7c7aba7e466311912f88fd27f7b"
    ):
        raise ValueError("B_LIBERO_package_changed")
    metadata = json.loads(
        (project / "runs/B_fast_assets_20261212_v3/source_snapshot.json").read_bytes()
    )
    with tarfile.open(package) as archive:
        files = {
            member.name: archive.extractfile(member).read() for member in archive if member.isfile()
        }
    scripts = {
        Path(name).name: base64.b64encode(data).decode()
        for name, data in files.items()
        if name.endswith(".py")
    }
    remote_bridge = REMOTE_CODE + "/overnight_20261212/fast_libero_bridge/"
    kernel_probe = shlex.quote(remote_bridge + "probe_fast_kernel.py")
    metadata_probe = shlex.quote(remote_bridge + "inspect_fast_libero.py")
    shell = f"""
set -eu
python3 - <<'PY'
import base64,hashlib,json,pathlib,tarfile
r=pathlib.Path({REMOTE_CODE!r})/'overnight_20261212'
source=r/'fast_official_source'
source.mkdir(exist_ok=True)
archive=r/'fast_delivery/Fast-RUA_293c7e176f8a47f36b50f72e4087414dc01a9fe3.tar.gz'
if hashlib.sha256(archive.read_bytes()).hexdigest()!={metadata["archive_sha256"]!r}:
 raise ValueError('official_archive_changed')
with tarfile.open(archive) as a:
 for m in a:
  if not m.isfile():continue
  relative=pathlib.Path(*pathlib.Path(m.name).parts[1:])
  target=(source/relative).resolve()
  if not target.is_relative_to(source.resolve()):raise ValueError('source_escape')
  target.parent.mkdir(parents=True,exist_ok=True)
  target.write_bytes(a.extractfile(m).read())
bridge=r/'fast_libero_bridge'
bridge.mkdir(exist_ok=True)
for name,data in {scripts!r}.items():(bridge/name).write_bytes(base64.b64decode(data))
for interpreter in ['/mnt/conda/wangxiaoyu/rua/env/bin/python',
                    '/mnt/conda/wangxiaoyu/rua/coder-env/bin/python']:
 print('interpreter_exists',interpreter,pathlib.Path(interpreter).exists())
print('source',source)
PY
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python {kernel_probe} \\
 --source {shlex.quote(REMOTE_CODE + "/overnight_20261212/fast_official_source")} \\
 --out {shlex.quote(REMOTE_CODE + "/overnight_20261212/fast_kernel_v1")}
PYTHONPATH=/home/wangxiaoyu/rua/worker_b8/sim_deps:/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO \\
/mnt/conda/wangxiaoyu/rua/env/bin/python {metadata_probe} \\
 --source {shlex.quote(REMOTE_CODE + "/overnight_20261212/fast_official_source")} \\
 --out {shlex.quote(REMOTE_CODE + "/overnight_20261212/fast_linux_libero_metadata_v1")}
"""
    with node_connection("207") as client:
        result = run(client, "bash -s", shell)
    output = project / "runs/A_robot_campaign_20261212_v1/fast_kernel_prepare_v1.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
