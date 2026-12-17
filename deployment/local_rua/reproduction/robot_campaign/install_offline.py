import hashlib
import json
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
ARCHIVE_SHA = "265a6cfdd244c17983d68b5680c06308ad318ef5e37b83e38baa91b1575fe072"


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def run(command, label):
    started = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True)
    record = dict(
        command=command,
        returncode=result.returncode,
        seconds=time.monotonic() - started,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    (ROOT / "logs" / (label + ".json")).write_text(json.dumps(record, indent=2))
    print(
        json.dumps(dict(stage=label, returncode=result.returncode, seconds=record["seconds"])),
        flush=True,
    )
    return result


def main():
    archive = ROOT / "B_offline_cp310_linux_v2.tar"
    if sha_file(archive) != ARCHIVE_SHA:
        raise ValueError("offline_archive_sha_mismatch")
    destination = ROOT / "offline_v2"
    destination.mkdir(exist_ok=True)
    with tarfile.open(archive) as handle:
        for member in handle.getmembers():
            target = (destination / member.name).resolve()
            if not target.is_relative_to(destination.resolve()) or member.issym() or member.islnk():
                raise ValueError("offline_archive_unsafe_member")
        handle.extractall(destination)
    inventory = json.loads((destination / "inventory.json").read_bytes())
    verified = []
    for record in inventory["wheels"]:
        relative = record["path"].replace("\\", "/")
        path = destination / relative
        actual = sha_file(path)
        if actual != record["sha256"] or actual != record["publisher_sha256"]:
            raise ValueError("offline_wheel_sha_mismatch:" + relative)
        verified.append(relative)
    (ROOT / "offline_wheels_verified.json").write_text(json.dumps(verified, indent=2))
    unique = {}
    alternatives = {}
    for path in sorted(destination.rglob("*.whl")):
        name, version, _, _ = parse_wheel_filename(path.name)
        name = canonicalize_name(name)
        alternatives.setdefault(name, []).append(str(path))
        if name not in unique or version < unique[name][0]:
            unique[name] = (version, path)
    (ROOT / "offline_wheel_selection.json").write_text(
        json.dumps(
            dict(
                policy="one_version_per_distribution_minimum_provided_then_pip_check",
                selected={name: str(value[1]) for name, value in unique.items()},
                alternatives=alternatives,
            ),
            indent=2,
        )
    )
    result = run(
        [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps"]
        + [str(unique[name][1]) for name in sorted(unique)],
        "offline_install_wheels_v2",
    )
    if result.returncode:
        print(result.stderr[-4000:], flush=True)
        raise SystemExit(result.returncode)
    wheels = ROOT / "built_wheels"
    wheels.mkdir(exist_ok=True)
    for name, label in [
        ("antlr4-python3-runtime-4.9.3.tar.gz", "antlr"),
        ("toppra-0.6.3.tar.gz", "toppra"),
    ]:
        source = destination / "logiv_dependencies" / name
        result = run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                "--no-index",
                "--no-deps",
                "--no-build-isolation",
                str(source),
                "--wheel-dir",
                str(wheels),
            ],
            "build_" + label,
        )
        if not result.returncode:
            matches = list(
                wheels.glob(("antlr4_python3_runtime" if label == "antlr" else "toppra") + "*.whl")
            )
            run(
                [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps"]
                + [str(path) for path in matches],
                "install_" + label,
            )
    check = run([sys.executable, "-m", "pip", "check"], "offline_pip_check")
    probes = {}
    for name in [
        "numpy",
        "scipy",
        "cv2",
        "sapien",
        "mplib",
        "open3d",
        "toppra",
        "trimesh",
        "sklearn",
        "warp",
        "quaternion",
        "yourdfpy",
        "openai",
    ]:
        result = run(
            [sys.executable, "-c", f"import {name}; print({name}.__file__)"], "import_" + name
        )
        probes[name] = dict(
            returncode=result.returncode, stdout=result.stdout, stderr=result.stderr
        )
    report = dict(
        wheels_verified=len(verified),
        imports=probes,
        pip_check_returncode=check.returncode,
        robot_run=False,
        torch_installed=False,
    )
    (ROOT / "offline_install_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
