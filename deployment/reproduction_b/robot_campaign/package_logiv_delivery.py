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
    logiv = project / "external/repro_sources/B_LOGIV"
    dependencies = project / "runs/B_robot_campaign_20261211_v1/logiv_dependencies"
    files = [
        (bridge / name, "B_bridge/" + name)
        for name in (
            "compile_once_entry.py",
            "logiv_entry.py",
            "logiv_bridge.py",
            "stage_logiv.py",
            "build_symbolic_tools.py",
            "prepare_logiv_execution.py",
        )
    ]
    files.extend(
        (path, "LOGIV/" + path.relative_to(logiv).as_posix())
        for path in sorted(logiv.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    )
    files.extend(
        (path, "logiv_dependencies/" + path.name)
        for path in sorted(dependencies.iterdir())
        if path.name == "dependencies.json" or path.name.startswith(("FastDownward_", "VAL_"))
    )
    files.append(
        (
            project / "docs/research/B/local_rua/logiv-execution-20261212.zh-CN.md",
            "LOGIV_EXECUTION.zh-CN.md",
        )
    )
    manifest = dict(
        scope="matched_adaptation_LOGIV_reconstructed_core",
        files=[
            dict(
                path=name,
                bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            for path, name in files
        ],
        compile_once_source_and_robotwin_assets_reused_from_A=True,
        model_GPU_robot_not_run_by_B=True,
    )
    metadata = args.out / "manifest.json"
    metadata.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    archive_path = args.out / "B_logiv_execution_20261212_v1.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        for path, name in files:
            archive.add(path, arcname=name, recursive=False)
        archive.add(metadata, arcname="manifest.json", recursive=False)
    with tarfile.open(archive_path) as archive:
        for row in manifest["files"]:
            actual = archive.extractfile(row["path"]).read()
            if hashlib.sha256(actual).hexdigest() != row["sha256"]:
                raise ValueError("packaged_file_changed:" + row["path"])
    receipt = dict(
        archive=str(archive_path),
        bytes=archive_path.stat().st_size,
        sha256=hashlib.sha256(archive_path.read_bytes()).hexdigest(),
        files_verified=len(files),
        all_member_hashes_verified=True,
    )
    (args.out / "archive_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
