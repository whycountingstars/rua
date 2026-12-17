import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import socket
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    names = [
        "numpy",
        "mujoco",
        "robosuite",
        "gym",
        "torch",
        "pillow",
        "httpx",
        "msgpack",
        "PyYAML",
        "rpent-libero",
        "rpent-liberopro",
    ]
    versions = {}
    for name in names:
        try:
            distribution = importlib.metadata.distribution(name)
            direct = distribution.read_text("direct_url.json")
            versions[name] = dict(
                version=distribution.version, direct_url=json.loads(direct) if direct else None
            )
        except importlib.metadata.PackageNotFoundError:
            versions[name] = dict(version=None)
    probes = {}
    for label, kwargs in [
        ("pass_fds", dict(pass_fds=(1,))),
        ("preexec_fn", dict(preexec_fn=lambda: None)),
    ]:
        try:
            result = subprocess.run(
                [sys.executable, "-c", "pass"], capture_output=True, timeout=10, **kwargs
            )
            probes[label] = dict(
                returncode=result.returncode, stderr=result.stderr.decode(errors="replace")
            )
        except (OSError, ValueError, AssertionError) as error:
            probes[label] = dict(error_type=type(error).__name__, error=str(error))
    try:
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        a.close()
        b.close()
        probes["AF_UNIX_socketpair"] = dict(supported=True)
    except (OSError, AttributeError) as error:
        probes["AF_UNIX_socketpair"] = dict(
            supported=False, error_type=type(error).__name__, error=str(error)
        )
    probes["resource_module"] = dict(available=importlib.util.find_spec("resource") is not None)
    source_files = [
        "harness/src/rua_harness/kernel/host.py",
        "harness/src/rua_harness/kernel/worker.py",
        "harness/src/rua_harness/kernel/sandbox.py",
        "harness/src/rua_harness/benches/session.py",
        "harness/src/rua_harness/benches/libero/sim.py",
        "harness/src/rua_harness/benches/libero/profiles.py",
        "harness/src/rua_harness/benches/libero/server.py",
        "harness/src/rua_harness/benches/libero/session.py",
        "harness/src/rua_harness/benches/run.py",
        "harness/src/rua_harness/runtime/episode.py",
        "harness/scripts/setup/setup_libero.sh",
        "harness/requirements.txt",
    ]
    payload = dict(
        scope="CPU_platform_import_metadata_only_no_sim_no_GPU_no_model",
        python=sys.version,
        executable=sys.executable,
        os_name=os.name,
        platform=platform.platform(),
        versions=versions,
        probes=probes,
        exact_upstream_source_hashes={
            name: hashlib.sha256((args.source / name).read_bytes()).hexdigest()
            for name in source_files
        },
        conclusion="Windows_unmodified_harness_blocked"
        if os.name == "nt"
        else "requires_actual_CPU_kernel_and_simulator_check",
    )
    (args.out / "review.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))


if __name__ == "__main__":
    main()
