import hashlib
import json
import zipfile
from pathlib import Path
from urllib.request import urlopen


def main():
    project = Path(__file__).resolve().parents[4]
    out = project / "runs/A_robot_campaign_20261212_v1"
    wheel = project / "runs/b8_wheels_20261204/robosuite-1.5.2-py3-none-any.whl"
    metadata = json.load(urlopen("https://pypi.org/pypi/robosuite/1.5.2/json", timeout=30))
    entry = next(item for item in metadata["urls"] if item["filename"] == wheel.name)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if digest != entry["digests"]["sha256"]:
        raise ValueError("local_wheel_not_exact_PyPI_release")
    with zipfile.ZipFile(wheel) as archive:
        by_suffix = {}
        for item in archive.infolist():
            suffix = Path(item.filename).suffix
            row = by_suffix.setdefault(suffix, dict(files=0, compressed_bytes=0))
            row["files"] += 1
            row["compressed_bytes"] += item.compress_size
    receipt = dict(
        filename=wheel.name,
        bytes=wheel.stat().st_size,
        sha256=digest,
        url=entry["url"],
        contents=by_suffix,
    )
    (out / "fast_sim_robosuite_wheel_identity.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    remote = "/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212"
    script = f"""set -euo pipefail
RC_OUT={remote}
cat > "$RC_OUT/build_fast_sim_overlay_v1.py" <<'PY'
import hashlib,json,pathlib,subprocess,zipfile
root=pathlib.Path({remote!r})
wheel=root/{wheel.name!r}
report={{'scope':'isolated_exact_robosuite_wheel_overlay','expected_sha256':{digest!r}}}
try:
 if not wheel.exists() or hashlib.sha256(wheel.read_bytes()).hexdigest()!={digest!r}:
  subprocess.run(['curl','-fL','--connect-timeout','15','--max-time','180','--retry','2','-o',str(wheel)+'.part',{entry["url"]!r}],check=True)
  pathlib.Path(str(wheel)+'.part').replace(wheel)
 if hashlib.sha256(wheel.read_bytes()).hexdigest()!={digest!r}:raise ValueError('wheel_integrity')
 overlay=root/'fast_sim_overlay_v1'
 overlay.mkdir(exist_ok=False)
 with zipfile.ZipFile(wheel) as archive:
  for item in archive.infolist():
   target=(overlay/item.filename).resolve()
   if not target.is_relative_to(overlay.resolve()):raise ValueError('unsafe_wheel_member')
  archive.extractall(overlay)
 report.update(status='passed',overlay=str(overlay),sha256={digest!r},files=len(list(overlay.rglob('*'))))
except Exception as exc:
 report.update(status='failed',error_type=type(exc).__name__,error=str(exc))
(root/'fast_sim_overlay_build_v1.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report))
PY
tmux new-session -d -s rua-fast-overlay-20261212 \\
 "python3 '$RC_OUT/build_fast_sim_overlay_v1.py' > '$RC_OUT/fast_sim_overlay_build_v1.log' 2>&1"
"""
    (out / "build_fast_sim_overlay_v1.sh").write_text(script, encoding="utf-8", newline="\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
