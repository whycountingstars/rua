import hashlib
import json
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        while data := handle.read(8 * 1024 * 1024):
            value.update(data)
    return value.hexdigest()


def run(command, label, cwd=None):
    start = time.monotonic()
    log = ROOT / "logs" / (label + ".log")
    with log.open("w") as handle:
        result = subprocess.run(command, cwd=cwd, stdout=handle, stderr=subprocess.STDOUT)
    receipt = dict(
        command=command,
        cwd=str(cwd),
        returncode=result.returncode,
        seconds=time.monotonic() - start,
        log=str(log),
    )
    (ROOT / "logs" / (label + ".json")).write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)
    if result.returncode:
        print(log.read_text()[-5000:], flush=True)
        raise SystemExit(result.returncode)


def main():
    for name in ["supplements.exit", "runtime207.exit"]:
        while not (ROOT / name).exists():
            time.sleep(3)
        if (ROOT / name).read_text().strip() != "0":
            raise RuntimeError("prerequisite_failed:" + name)
    manifest = json.loads((ROOT / "runtime_manifest.json").read_bytes())
    wheels = []
    for record in manifest:
        path = ROOT / "runtime_wheels" / record["filename"]
        if path.stat().st_size != record["bytes"] or digest(path) != record["sha256"]:
            raise ValueError("runtime_wheel_integrity:" + path.name)
        wheels.append(str(path))
    torch = ROOT / "downloads/torch-2.8.0+cu128-cp310-cp310-manylinux_2_28_x86_64.whl"
    if digest(torch) != "0c96999d15cf1f13dd7c913e0b21a9a355538e6cfc10861a17158320292f5954":
        raise ValueError("torch_wheel_integrity")
    vision = ROOT / "downloads/torchvision-0.23.0+cu128-cp310-cp310-manylinux_2_28_x86_64.whl"
    run(
        [sys.executable, "-m", "pip", "install", "--no-index", "--no-deps"]
        + wheels
        + [str(torch), str(vision)],
        "install_torch_runtime",
    )
    run(
        [sys.executable, "-c", "import torch; print(torch.__version__,torch.version.cuda)"],
        "torch_import_cpu",
    )
    sources = json.loads((ROOT / "build_sources.json").read_bytes())
    build_root = ROOT / "build_sources"
    build_root.mkdir(exist_ok=True)
    for record in sources:
        archive = ROOT / (record["package"] + ".tar.gz")
        if digest(archive) != record["sha256"]:
            raise ValueError("build_source_integrity")
        with tarfile.open(archive) as handle:
            members = handle.getmembers()
            for member in members:
                if (
                    not (build_root / member.name).resolve().is_relative_to(build_root.resolve())
                    or member.issym()
                    or member.islnk()
                ):
                    raise ValueError("unsafe_build_source")
            handle.extractall(build_root)
            directory = build_root / members[0].name.split("/")[0]
        if record["package"] == "pytorch3d":
            continue
        env_version = "0.0.0+git.d64c4b0" if record["package"] == "curobo" else None
        if env_version:
            os.environ["SETUPTOOLS_SCM_PRETEND_VERSION"] = env_version
        run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "--no-build-isolation",
                "-v",
                str(directory),
            ],
            "build_" + record["package"],
            cwd=directory,
        )
    run(
        [
            sys.executable,
            "-c",
            "import curobo,clip; from curobo.wrap.reacher.motion_gen import MotionGen; "
            "print(curobo.__file__,clip.__file__)",
        ],
        "motiongen_import",
    )
    (ROOT / "runtime_build_completed.json").write_text(
        json.dumps(
            dict(
                completed=True,
                torch="2.8.0+cu128",
                cuda="12.8",
                architecture=os.environ.get("TORCH_CUDA_ARCH_LIST"),
                robot_run=False,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
