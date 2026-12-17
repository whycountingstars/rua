import argparse
import ast
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    checks = []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    delivery = json.loads((args.delivery / "delivery.json").read_bytes())
    frozen = delivery["files_sha256"]
    for name, expected in frozen.items():
        check(
            "delivery_frozen_sha:" + name,
            hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() == expected,
        )
    camera_path = args.official / "envs/camera/camera.py"
    observe_path = args.runtime / "observe.py"
    with tarfile.open(args.archive) as tar:
        members = [member for member in tar if member.name.endswith("/envs/camera/camera.py")]
        check(
            "camera_source_matches_original_archive",
            len(members) == 1 and tar.extractfile(members[0]).read() == camera_path.read_bytes(),
        )
    camera_tree = ast.parse(camera_path.read_text(encoding="utf-8"))
    camera_node = next(
        node
        for node in camera_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Camera"
    )
    methods = {"update_picture", "get_rgb", "get_rgba", "get_depth", "get_config"}
    camera_node.body = [
        node
        for node in camera_node.body
        if isinstance(node, ast.FunctionDef) and node.name in methods
    ]
    observe_tree = ast.parse(observe_path.read_text(encoding="utf-8"))
    capture_node = next(
        node
        for node in observe_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "capture"
    )
    namespace = {"np": np}
    exec(
        compile(
            ast.Module(body=[camera_node, capture_node], type_ignores=[]), "<original>", "exec"
        ),
        namespace,
    )
    wrapper_tree = ast.parse((args.delivery / "capture_reuse_entry.py").read_text(encoding="utf-8"))
    wrapper_node = next(
        node
        for node in wrapper_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "reuse_capture"
    )
    exec(
        compile(ast.Module(body=[wrapper_node], type_ignores=[]), "<candidate_wrapper>", "exec"),
        namespace,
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
                rng = np.random.default_rng(frame + sum(map(ord, self.name)))
                data = rng.uniform(-0.1, 1.1, size=(5, 7, 4)).astype(np.float32)
                if channel == "Position":
                    data[:, :, 2] = -rng.uniform(0.1, 2.0, size=(5, 7))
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

    cases = []
    for wrist, extra in [(True, False), (False, False), (True, True)]:
        for frame in (1, 2, 3):
            original_task, original_calls = fixture(wrist, extra, frame)
            candidate_task, candidate_calls = fixture(wrist, extra, frame)
            expected = namespace["capture"](original_task)
            actual, counts = namespace["reuse_capture"](candidate_task, namespace["capture"])
            label = f"wrist{wrist}_extra{extra}_frame{frame}"
            check(
                "exact_outputs:" + label,
                all(
                    np.array_equal(left, right) and left.dtype == right.dtype
                    for left, right in zip(expected[:2], actual[:2], strict=True)
                )
                and all(np.array_equal(expected[2][key], actual[2][key]) for key in expected[2]),
            )
            cameras = original_task.cameras.static_camera_name + (
                ["left_camera", "right_camera"] if wrist else []
            )
            check(
                "only_duplicate_color_removed:" + label,
                all(
                    original_calls[name + ":Color"] == 2 and candidate_calls[name + ":Color"] == 1
                    for name in cameras
                )
                and {
                    key: value
                    for key, value in original_calls.items()
                    if not key.endswith(":Color")
                }
                == {
                    key: value
                    for key, value in candidate_calls.items()
                    if not key.endswith(":Color")
                },
            )
            check("wrapper_metrics:" + label, counts == {"requests": 2, "readbacks": 1})
            check(
                "method_restored:" + label,
                "get_rgba" not in vars(candidate_task.cameras),
            )
            candidate_task.cameras.get_rgba = lambda: None
            try:
                namespace["reuse_capture"](candidate_task, namespace["capture"])
            except ValueError as error:
                rejected = str(error) == "preexisting_instance_get_rgba_override"
            else:
                rejected = False
            check("preexisting_override_rejection_implemented:" + label, rejected)
            cases.append(label)

    for failure in [("head_camera", "Color"), ("head_camera", "Position")]:
        task, _ = fixture(True, False, 1, failure)
        try:
            namespace["reuse_capture"](task, namespace["capture"])
        except RuntimeError as error:
            propagated = str(error) == "fixture_readback_error"
        else:
            propagated = False
        check(
            "exception_propagation_and_restore:" + str(failure),
            propagated and "get_rgba" not in vars(task.cameras),
        )

    report = dict(
        scope="A_exact_development_wrapper_on_original_methods_CPU_fixtures",
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        cases=cases,
        delivery=delivery,
        limitations=[
            "Synthetic texture buffers; no SAPIEN/GPU/robot",
            "No real performance benefit claimed",
            "Runner outcome/equality/cost still require A frozen development experiment",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(passed=report["all_checks_passed"], checks=len(checks))))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
