import argparse
import hashlib
import json
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    root = args.project.resolve()
    assets = root / "runs/B_fast_assets_20261212_v3"
    runtime = root / "runs/B_fast_runtime_20261212_v1"
    files = [(path, path.name) for path in assets.glob("*.tar.gz")]
    files.extend(
        (path, "checkpoint_config/" + path.name)
        for path in (assets / "checkpoint/files").iterdir()
        if path.is_file()
    )
    files.extend((path, "runtime/" + path.name) for path in runtime.iterdir() if path.is_file())
    files.extend(
        (assets / name, "source_evidence/" + name)
        for name in (
            "small_files.json",
            "source_snapshot.json",
            "weight_manifest.json",
            "review.json",
        )
    )
    files.append((root / "deployment/reproduction_b/fast4b_probe.py", "B_bridge/fast4b_probe.py"))
    files.append(
        (
            root / "docs/research/B/local_rua/fast4b-execution-20261212.zh-CN.md",
            "FAST4B_EXECUTION.zh-CN.md",
        )
    )
    manifest = [
        dict(
            path=name,
            bytes=path.stat().st_size,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path, name in files
    ]
    destination = args.out / "B_fast_execution_20261212_v1.tar.gz"
    with tarfile.open(destination, "w:gz") as archive:
        for path, name in files:
            archive.add(path, arcname=name, recursive=False)
    with tarfile.open(destination) as archive:
        for item in manifest:
            if (
                hashlib.sha256(archive.extractfile(item["path"]).read()).hexdigest()
                != item["sha256"]
            ):
                raise ValueError("packaged_file_hash_mismatch")
    receipt = dict(
        path=str(destination),
        bytes=destination.stat().st_size,
        sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
        files=manifest,
        all_members_verified=True,
    )
    (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in receipt.items() if key != "files"}))


if __name__ == "__main__":
    main()
