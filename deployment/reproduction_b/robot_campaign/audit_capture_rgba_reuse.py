import argparse
import ast
import copy
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np


def candidate_capture(task, original):
    cameras = task.cameras
    if "get_rgba" in vars(cameras):
        raise ValueError("preexisting_instance_get_rgba_override")
    saved = cameras.get_rgba
    cached = None

    def once():
        nonlocal cached
        if cached is None:
            cached = saved()
        return cached

    cameras.get_rgba = once
    try:
        return original(task)
    finally:
        del cameras.get_rgba


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    camera_file = args.official / "envs/camera/camera.py"
    observe_file = args.runtime / "observe.py"
    tree = ast.parse(camera_file.read_text(encoding="utf-8"))
    camera_node = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Camera"
    )
    methods = {"update_picture", "get_rgb", "get_rgba", "get_depth", "get_config"}
    camera_node = copy.deepcopy(camera_node)
    camera_node.body = [
        node
        for node in camera_node.body
        if isinstance(node, ast.FunctionDef) and node.name in methods
    ]
    observe_tree = ast.parse(observe_file.read_text(encoding="utf-8"))
    capture_node = next(
        node
        for node in observe_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "capture"
    )
    namespace = {"np": np}
    exec(
        compile(
            ast.Module(body=[camera_node, capture_node], type_ignores=[]),
            "<original_capture_methods>",
            "exec",
        ),
        namespace,
    )
    original = namespace["capture"]
    checks = []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))

    with tarfile.open(args.archive) as tar:
        members = [member for member in tar if member.name.endswith("/envs/camera/camera.py")]
        check(
            "camera_source_matches_original_archive",
            len(members) == 1 and tar.extractfile(members[0]).read() == camera_file.read_bytes(),
        )

    def fixture(wrist, extra, frame, failure=None):
        calls = Counter()

        class CameraBuffer:
            def __init__(self, name):
                self.name = name
                self.entity = SimpleNamespace()

            def take_picture(self):
                calls[self.name + ":take_picture"] += 1

            def get_picture(self, channel):
                calls[self.name + ":" + channel] += 1
                if failure == (self.name, channel):
                    raise RuntimeError("fixture_readback_error")
                random = np.random.default_rng(frame + sum(map(ord, self.name)))
                data = random.uniform(-0.1, 1.1, size=(5, 7, 4)).astype(np.float32)
                if channel == "Position":
                    data[:, :, 2] = -random.uniform(0.1, 2.0, size=(5, 7))
                return data

            def get_intrinsic_matrix(self):
                calls[self.name + ":intrinsic"] += 1
                return np.eye(3)

            def get_extrinsic_matrix(self):
                calls[self.name + ":extrinsic"] += 1
                return np.eye(3, 4)

            def get_model_matrix(self):
                calls[self.name + ":model"] += 1
                return np.eye(4)

        camera = namespace["Camera"]()
        camera.collect_wrist_camera = wrist
        camera.collect_head_camera = True
        camera.left_camera = CameraBuffer("left_camera")
        camera.right_camera = CameraBuffer("right_camera")
        camera.static_camera_name = ["head_camera"] + (["front_camera"] if extra else [])
        camera.static_camera_list = [CameraBuffer(name) for name in camera.static_camera_name]

        def render():
            calls["update_render"] += 1

        return SimpleNamespace(cameras=camera, _update_render=render), calls

    samples = []
    for wrist, extra in [(True, False), (False, False), (True, True)]:
        for frame in (1, 2, 3):
            a, before = fixture(wrist, extra, frame)
            b, after = fixture(wrist, extra, frame)
            expected = original(a)
            actual = candidate_capture(b, original)
            label = f"wrist{wrist}_extra{extra}_frame{frame}"
            check(
                "RGB_depth_cal_exact:" + label,
                all(
                    np.array_equal(x, y) and x.dtype == y.dtype
                    for x, y in zip(expected[:2], actual[:2], strict=True)
                )
                and all(np.array_equal(expected[2][key], actual[2][key]) for key in expected[2]),
            )
            camera_names = a.cameras.static_camera_name + (
                ["left_camera", "right_camera"] if wrist else []
            )
            check(
                "duplicate_Color_only_removed:" + label,
                all(
                    before[name + ":Color"] == 2 and after[name + ":Color"] == 1
                    for name in camera_names
                )
                and {key: count for key, count in before.items() if not key.endswith(":Color")}
                == {key: count for key, count in after.items() if not key.endswith(":Color")},
            )
            check("instance_method_restored:" + label, "get_rgba" not in vars(b.cameras))
            first = actual[0].copy()
            again = candidate_capture(b, original)
            check(
                "no_cross_capture_cache:" + label,
                np.array_equal(first, again[0])
                and after["head_camera:Color"] == 2
                and after["update_render"] == 2,
            )
            samples.append(
                dict(
                    case=label,
                    original_calls=dict(before),
                    candidate_calls_first_and_second=dict(after),
                )
            )
    for failure in [("head_camera", "Color"), ("head_camera", "Position")]:
        task, _ = fixture(True, False, 1, failure)
        raised = False
        try:
            candidate_capture(task, original)
        except RuntimeError:
            raised = True
        check(
            "error_propagation_and_restore:" + str(failure),
            raised and "get_rgba" not in vars(task.cameras),
        )
    report = dict(
        scope="Original_camera_and_capture_methods_CPU_buffer_replay_not_GPU_or_robot",
        proposed_single_change="Reuse_get_rgba_result_only_within_one_existing_capture",
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        samples=samples,
        source_hashes={
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (camera_file, observe_file, Path(__file__))
        },
        limitations=[
            "Camera buffers synthetic; original methods executed without SAPIEN import",
            "No measured real GPU readback or episode speed benefit",
            "Single synchronous original Camera instance only, no concurrent getter consumers",
            "Must assert no preexisting instance get_rgba override before any production hook",
            "Preserve rendering, pictures, Position reads, alpha quantization and calibration",
            "No reduced camera set/resolution, removed update or cross-frame reuse",
            "Real gate needs exact RGB/depth/calibration/actions/steps and complete costs",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"])))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
