import argparse
import functools
import hashlib
import inspect
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace


def reuse_capture(task, original):
    cameras = task.cameras
    if "get_rgba" in vars(cameras):
        raise ValueError("preexisting_instance_get_rgba_override")
    saved = cameras.get_rgba
    cached = None
    counts = {"requests": 0, "readbacks": 0}

    def once():
        nonlocal cached
        counts["requests"] += 1
        if cached is None:
            cached = saved()
            counts["readbacks"] += 1
        return cached

    cameras.get_rgba = once
    try:
        return original(task), counts
    finally:
        del cameras.get_rgba


def install(work):
    import observe

    expected = "24761f03b6a9a13367480782784305f3d468b05fcdd91a04c9a1c1f1d6d50d06"
    if hashlib.sha256(Path(observe.__file__).read_bytes()).hexdigest() != expected:
        raise ValueError("capture_observe_source_mismatch")
    camera_path = work / "campaign/official/envs/camera/camera.py"
    if hashlib.sha256(camera_path.read_bytes()).hexdigest() != (
        "e4d17e99c8a68f44a12bef248a2164f52206efeaf24168172b778cc1e32832dd"
    ):
        raise ValueError("capture_camera_source_mismatch")
    original = observe.capture
    lock = threading.Lock()

    @functools.wraps(original)
    def capture(task):
        if Path(inspect.getfile(type(task.cameras))).resolve() != camera_path.resolve():
            raise ValueError("capture_camera_class_path_mismatch")
        if not lock.acquire(blocking=False):
            raise RuntimeError("concurrent_capture_not_supported")
        started = time.perf_counter()
        try:
            result, counts = reuse_capture(task, original)
            row = dict(
                **counts,
                capture_seconds=time.perf_counter() - started,
                cache_lifetime="one_original_capture_only",
                rgb_sha256=hashlib.sha256(result[0].tobytes()).hexdigest(),
                depth_sha256=hashlib.sha256(result[1].tobytes()).hexdigest(),
                wrapper_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            )
            with (work / "campaign/capture_reuse_calls.jsonl").open("a") as handle:
                handle.write(json.dumps(row) + "\n")
            return result
        finally:
            lock.release()

    observe.capture = capture


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--contracts", type=Path, required=True)
    args = parser.parse_args()
    if json.loads(args.contracts.read_bytes()) != {"can": {"skill": "move_can_pot_d885e5"}}:
        raise ValueError("capture_development_scope_mismatch")
    sys.path.insert(0, str(args.bridge.resolve()))
    import measured_entry
    from compile_once_entry import worker

    measured_entry._WORK = args.work_root.resolve()

    def hook():
        measured_entry.install_timers()
        install(args.work_root.resolve())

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
