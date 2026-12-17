import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    payload = dict(
        scope="CPU_original_harness_kernel_only_no_robot_no_model_no_GPU", status="not_run"
    )
    kernel = None
    try:
        if os.name != "posix":
            payload.update(
                status="unsupported",
                reason="official_kernel_requires_posix_resource_and_fd_passing",
            )
            return
        source = args.source.resolve() / "harness/src"
        sys.path.insert(0, str(source))
        import rua_harness.kernel.host as host
        from rua_harness.kernel.host import Kernel

        if Path(host.__file__).resolve() != source / "rua_harness/kernel/host.py":
            raise ValueError("unexpected_official_kernel_module_path")
        events = []

        def dispatch(*args):
            raise AssertionError("CPU_kernel_probe_must_not_call_robot")

        kernel = Kernel(
            args.out / "workspace", dispatch, cpu_s=5, idle_s=15, total_s=30, log=events.append
        )
        first = kernel.run("value = 3\nprint(value)")
        second = kernel.run("print(value + 4)")
        payload.update(
            status="passed"
            if first.output.strip() == "3"
            and second.output.strip() == "7"
            and first.error is None
            and second.error is None
            and not first.calls
            and not second.calls
            else "failed",
            first=vars(first),
            second=vars(second),
            events=events,
            sandbox_note=kernel.sandbox_note,
            source_sha256={
                name: hashlib.sha256(
                    (source / "rua_harness/kernel" / name).read_bytes()
                ).hexdigest()
                for name in ["host.py", "worker.py", "sandbox.py", "wire.py"]
            },
        )
    except Exception as error:
        payload.update(status="failed", error_type=type(error).__name__, error=str(error))
    finally:
        if kernel is not None:
            kernel.close()
        payload["elapsed_seconds"] = time.monotonic() - started
        (args.out / "review.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload))


if __name__ == "__main__":
    main()
