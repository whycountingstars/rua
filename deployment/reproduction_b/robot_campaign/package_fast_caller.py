import argparse
import hashlib
import json
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    project = args.project.resolve()
    bridge = project / "deployment/reproduction_b/robot_campaign"
    files = [
        (bridge / name, "B_bridge/" + name)
        for name in (
            "compile_once_entry.py",
            "fast_caller_entry.py",
            "stage_fast_caller.py",
            "check_fast_caller.py",
        )
    ]
    files.append(
        (
            project / "docs/research/B/local_rua/fast-caller-adaptation-20261212.zh-CN.md",
            "FAST_CALLER.zh-CN.md",
        )
    )
    target = args.out / "B_fast_caller_20261212_v1.tar.gz"
    with tarfile.open(target, "w:gz") as archive:
        for path, name in files:
            archive.add(path, arcname=name, recursive=False)
    manifest = [
        dict(path=name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        for path, name in files
    ]
    with tarfile.open(target) as archive:
        for item in manifest:
            if (
                hashlib.sha256(archive.extractfile(item["path"]).read()).hexdigest()
                != item["sha256"]
            ):
                raise ValueError("packaged_file_changed")
    receipt = dict(
        path=str(target),
        bytes=target.stat().st_size,
        sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        files=manifest,
    )
    (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in receipt.items() if key != "files"}))


if __name__ == "__main__":
    main()
