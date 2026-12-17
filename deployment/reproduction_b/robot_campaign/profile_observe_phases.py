import argparse
import functools
import hashlib
import json
import sys
import time
from pathlib import Path


def install(directory):
    import observe

    original = observe.observe
    identity = {
        "observe_source_sha256": hashlib.sha256(Path(observe.__file__).read_bytes()).hexdigest(),
        "profiler_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "identity.json").write_text(json.dumps(identity, indent=2), encoding="utf-8")
    active = False

    @functools.wraps(original)
    def profiled(task, detect, role_names, out=None):
        nonlocal active
        if active:
            raise RuntimeError("observe_phase_profiler_requires_single_nonrecursive_worker")
        active = True
        records = []
        capture, assignment = observe.capture, observe.pf.assign_roles

        def measured(name, function):
            @functools.wraps(function)
            def call(*args, **kwargs):
                started = time.perf_counter()
                status = "returned"
                try:
                    return function(*args, **kwargs)
                except BaseException:
                    status = "raised"
                    raise
                finally:
                    records.append(
                        dict(phase=name, seconds=time.perf_counter() - started, status=status)
                    )

            return call

        observe.capture = measured("capture_including_render_camera_and_readback", capture)
        observe.pf.assign_roles = measured("assignment_including_lazy_model_load", assignment)
        started = time.perf_counter()
        status = "returned"
        try:
            return original(task, measured("detect", detect), role_names, out)
        except BaseException:
            status = "raised"
            raise
        finally:
            total = time.perf_counter() - started
            observe.capture, observe.pf.assign_roles = capture, assignment
            active = False
            row = dict(
                observation_directory=str(out) if out is not None else None,
                total_seconds=total,
                status=status,
                phases=records,
                residual_write_validation_and_wrapper_seconds=total
                - sum(value["seconds"] for value in records),
                clock="host_perf_counter_no_added_CUDA_synchronize",
                no_additional_capture_or_detection=True,
            )
            with (directory / "observe_phases.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")

    observe.observe = profiled
    return original


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.bridge.resolve()))
    from types import SimpleNamespace

    import measured_entry
    from compile_once_entry import worker

    measured_entry._WORK = args.work_root.resolve()

    def hook():
        measured_entry.install_timers()
        install(args.out)

    worker(
        SimpleNamespace(
            work_root=args.work_root,
            clip_path=args.clip_path,
            device_uuid=args.device_uuid,
            seed=args.seed,
            operation="episode",
            candidate="F",
            episode_hook=hook,
        )
    )


if __name__ == "__main__":
    main()
