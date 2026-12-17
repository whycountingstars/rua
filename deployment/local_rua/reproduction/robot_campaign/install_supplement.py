import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    archive = ROOT / args.archive
    with archive.open("rb") as handle:
        actual = (
            hashlib.file_digest(handle, "sha256").hexdigest()
            if hasattr(hashlib, "file_digest")
            else None
        )
        if actual is None:
            digest = hashlib.sha256()
            while data := handle.read(8 * 1024 * 1024):
                digest.update(data)
            actual = digest.hexdigest()
    if actual != args.sha256:
        raise ValueError("supplement_archive_sha_mismatch")
    destination = ROOT / (args.archive + ".unpacked")
    destination.mkdir(exist_ok=True)
    with tarfile.open(archive) as handle:
        for member in handle.getmembers():
            target = (destination / member.name).resolve()
            if not target.is_relative_to(destination.resolve()) or member.issym() or member.islnk():
                raise ValueError("unsafe_supplement_member")
        handle.extractall(destination)
    wheels = sorted(destination.rglob("*.whl"))
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps"]
        + [str(p) for p in wheels],
        capture_output=True,
        text=True,
    )
    record = dict(
        archive=str(archive),
        sha256=actual,
        wheels=len(wheels),
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    (ROOT / "logs" / (args.archive + ".install.json")).write_text(json.dumps(record, indent=2))
    print(json.dumps(record), flush=True)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
