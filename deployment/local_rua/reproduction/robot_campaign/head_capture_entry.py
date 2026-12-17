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


def head_call(cameras, original):
    names, items = cameras.static_camera_name, cameras.static_camera_list
    if len(names) != len(items) or names.count("head_camera") != 1:
        raise ValueError("head_camera_set_not_unique_aligned")
    if cameras.collect_head_camera is not True:
        raise ValueError("head_camera_not_enabled")
    previous = cameras.collect_wrist_camera
    index = names.index("head_camera")
    cameras.collect_wrist_camera = False
    cameras.static_camera_name = [names[index]]
    cameras.static_camera_list = [items[index]]
    try:
        return original()
    finally:
        cameras.collect_wrist_camera = previous
        cameras.static_camera_name = names
        cameras.static_camera_list = items


def install(work):
    import observe

    if hashlib.sha256(Path(observe.__file__).read_bytes()).hexdigest() != (
        "24761f03b6a9a13367480782784305f3d468b05fcdd91a04c9a1c1f1d6d50d06"
    ):
        raise ValueError("head_capture_observe_source_mismatch")
    camera_path = work / "campaign/official/envs/camera/camera.py"
    if hashlib.sha256(camera_path.read_bytes()).hexdigest() != (
        "e4d17e99c8a68f44a12bef248a2164f52206efeaf24168172b778cc1e32832dd"
    ):
        raise ValueError("head_capture_camera_source_mismatch")
    original_capture = observe.capture
    lock = threading.Lock()
    method_names = ("update_picture", "get_rgb", "get_depth", "get_config")

    @functools.wraps(original_capture)
    def capture(task):
        cameras = task.cameras
        if Path(inspect.getfile(type(cameras))).resolve() != camera_path.resolve():
            raise ValueError("head_capture_camera_class_path_mismatch")
        if any(name in vars(cameras) for name in (*method_names, "get_rgba")):
            raise ValueError("head_capture_preexisting_instance_override")
        if not lock.acquire(blocking=False):
            raise RuntimeError("head_capture_concurrent_capture")
        started = time.perf_counter()
        counts = {name: 0 for name in method_names}
        installed = []
        try:
            for name in method_names:
                original = getattr(cameras, name)

                def wrapped(original=original, name=name):
                    counts[name] += 1
                    return head_call(cameras, original)

                setattr(cameras, name, wrapped)
                installed.append(name)
            result = original_capture(task)
            row = dict(
                methods=counts,
                capture_seconds=time.perf_counter() - started,
                wrapper_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                rgb_sha256=hashlib.sha256(result[0].tobytes()).hexdigest(),
                depth_sha256=hashlib.sha256(result[1].tobytes()).hexdigest(),
                original_update_render_unmodified=True,
                acquired_camera_names=["head_camera"],
                cache_used=False,
            )
            with (work / "campaign/head_capture_calls.jsonl").open("a") as handle:
                handle.write(json.dumps(row) + "\n")
            return result
        finally:
            for name in installed:
                delattr(cameras, name)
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
        raise ValueError("head_capture_development_scope_mismatch")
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
