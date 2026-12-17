import argparse
import ast
import copy
import hashlib
import importlib.util
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--camera", type=Path, required=True)
    parser.add_argument("--observe", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    checks, samples = [], []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    delivery = json.loads((args.delivery / "delivery.json").read_bytes())
    for name, expected in delivery["files_sha256"].items():
        check(
            "frozen_sha:" + name,
            hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() == expected,
        )
    spec = importlib.util.spec_from_file_location(
        "b_exact_head_entry", args.delivery / "head_capture_entry.py"
    )
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    tree = ast.parse(args.camera.read_text(encoding="utf-8"))
    full_camera = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Camera"
    )
    methods = {"update_picture", "get_rgb", "get_rgba", "get_depth", "get_config"}
    selected = copy.deepcopy(full_camera)
    selected.body = [
        node for node in selected.body if isinstance(node, ast.FunctionDef) and node.name in methods
    ]
    check(
        "capture_methods_do_not_read_head_index",
        not any(
            isinstance(node, ast.Attribute) and node.attr == "head_camera_id"
            for node in ast.walk(selected)
        ),
    )
    check(
        "outside_closure_get_pcd_reads_head_index",
        any(
            isinstance(node, ast.Attribute) and node.attr == "head_camera_id"
            for method in full_camera.body
            if isinstance(method, ast.FunctionDef) and method.name == "get_pcd"
            for node in ast.walk(method)
        ),
    )
    observe_tree = ast.parse(args.observe.read_text(encoding="utf-8"))
    capture_node = next(
        node
        for node in observe_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "capture"
    )
    patched_names = methods - {"get_rgba"}
    with tempfile.TemporaryDirectory(prefix="B_head_capture_") as temp:
        work = Path(temp)
        camera_path = work / "campaign/official/envs/camera/camera.py"
        camera_path.parent.mkdir(parents=True)
        camera_path.write_bytes(args.camera.read_bytes())
        camera_module = ModuleType("b_original_camera_methods")
        camera_module.__file__ = str(camera_path)
        camera_module.np = np
        sys.modules[camera_module.__name__] = camera_module
        exec(
            compile(ast.Module(body=[selected], type_ignores=[]), str(camera_path), "exec"),
            camera_module.__dict__,
        )
        observe_module = ModuleType("observe")
        observe_module.__file__ = str(args.observe.resolve())
        exec(
            compile(ast.Module(body=[capture_node], type_ignores=[]), str(args.observe), "exec"),
            observe_module.__dict__,
        )
        previous_observe = sys.modules.get("observe")
        sys.modules["observe"] = observe_module
        original_capture = observe_module.capture
        entry.install(work)
        candidate_capture = observe_module.capture

        def fixture(wrist=True, head_index=1, frame=1, failure=None):
            calls = Counter()
            state = dict(frame=frame)

            class Buffer:
                def __init__(self, name):
                    self.name = name

                def touch(self, channel):
                    calls[self.name + ":" + channel] += 1
                    if failure == (self.name, channel):
                        raise RuntimeError("fixture_failure")

                def take_picture(self):
                    self.touch("picture")

                def get_picture(self, channel):
                    self.touch(channel)
                    rng = np.random.default_rng(state["frame"] + sum(map(ord, self.name)))
                    data = rng.uniform(-0.1, 1.1, size=(5, 7, 4)).astype(np.float32)
                    if channel == "Position":
                        data[:, :, 2] = -rng.uniform(0.1, 2.0, size=(5, 7))
                    return data

                def get_intrinsic_matrix(self):
                    self.touch("intrinsic")
                    return np.eye(3)

                def get_extrinsic_matrix(self):
                    self.touch("extrinsic")
                    return np.eye(3, 4)

                def get_model_matrix(self):
                    self.touch("model")
                    return np.eye(4)

            camera = camera_module.Camera()
            camera.collect_wrist_camera = wrist
            camera.collect_head_camera = True
            camera.static_camera_name = ["front_camera", "side_camera"]
            camera.static_camera_name.insert(head_index, "head_camera")
            camera.static_camera_list = [Buffer(name) for name in camera.static_camera_name]
            camera.left_camera, camera.right_camera = Buffer("left"), Buffer("right")
            names, items = camera.static_camera_name, camera.static_camera_list

            def render():
                calls["render"] += 1
                if (
                    camera.collect_wrist_camera != wrist
                    or camera.static_camera_name is not names
                    or camera.static_camera_list is not items
                ):
                    raise AssertionError("render_saw_mutated_camera_state")
                state["frame"] += 1
                if failure == ("render", "render"):
                    raise RuntimeError("fixture_failure")

            task = SimpleNamespace(cameras=camera, _update_render=render)
            return task, calls, names, items

        def restored(task, wrist, names, items):
            camera = task.cameras
            return (
                camera.collect_wrist_camera == wrist
                and camera.static_camera_name is names
                and camera.static_camera_list is items
                and not any(name in vars(camera) for name in patched_names)
            )

        for wrist in (True, False):
            for head_index in (0, 1, 2):
                left, before, _, _ = fixture(wrist, head_index)
                right, after, names, items = fixture(wrist, head_index)
                expected, actual = original_capture(left), candidate_capture(right)
                label = f"wrist{wrist}_headindex{head_index}"
                check(
                    "exact_outputs:" + label,
                    all(
                        np.array_equal(x, y) and x.dtype == y.dtype
                        for x, y in zip(expected[:2], actual[:2], strict=True)
                    )
                    and expected[2].keys() == actual[2].keys()
                    and all(
                        np.array_equal(expected[2][key], actual[2][key]) for key in expected[2]
                    ),
                )
                check(
                    "only_unused_acquisition_removed:" + label,
                    all(
                        value == after[key]
                        for key, value in before.items()
                        if key.startswith("head_camera:") or key == "render"
                    )
                    and all(key.startswith("head_camera:") or key == "render" for key in after),
                )
                check("head_Color_still_read_twice:" + label, after["head_camera:Color"] == 2)
                check(
                    "identity_and_methods_restored:" + label, restored(right, wrist, names, items)
                )
                second = candidate_capture(right)
                check(
                    "fresh_next_frame_no_cache:" + label,
                    not np.array_equal(actual[0], second[0])
                    and after["render"] == 2
                    and after["head_camera:picture"] == 2,
                )
                samples.append(
                    dict(
                        case=label,
                        original_calls=dict(before),
                        candidate_calls_two_frames=dict(after),
                    )
                )
        for failure in [
            ("head_camera", "picture"),
            ("head_camera", "Color"),
            ("head_camera", "Position"),
            ("head_camera", "intrinsic"),
            ("render", "render"),
        ]:
            task, _, names, items = fixture(failure=failure)
            try:
                candidate_capture(task)
            except RuntimeError as error:
                raised = str(error) == "fixture_failure"
            else:
                raised = False
            check(
                "exception_restore:" + str(failure), raised and restored(task, True, names, items)
            )
            clean, _, _, _ = fixture()
            check(
                "lock_released_after_failure:" + str(failure),
                candidate_capture(clean)[0].shape == (5, 7, 3),
            )
        for kind in ("duplicate", "missing", "misaligned", "disabled"):
            task, _, names, items = fixture()
            if kind == "duplicate":
                names[0] = "head_camera"
            elif kind == "missing":
                names[1] = "other"
            elif kind == "misaligned":
                items.pop()
            else:
                task.cameras.collect_head_camera = False
            try:
                candidate_capture(task)
            except ValueError:
                raised = True
            else:
                raised = False
            check("reject_invalid_head:" + kind, raised and restored(task, True, names, items))
        for name in methods:
            task, _, _, _ = fixture()

            def sentinel():
                return None

            setattr(task.cameras, name, sentinel)
            try:
                candidate_capture(task)
            except ValueError as error:
                raised = str(error) == "head_capture_preexisting_instance_override"
            else:
                raised = False
            check(
                "reject_preserve_override:" + name,
                raised and getattr(task.cameras, name) is sentinel,
            )
        task, _, names, items = fixture()
        other, _, _, _ = fixture()
        normal_render = task._update_render

        def reentrant_render():
            try:
                candidate_capture(other)
            except RuntimeError as error:
                check(
                    "concurrent_other_capture_rejected",
                    str(error) == "head_capture_concurrent_capture",
                )
            else:
                check("concurrent_other_capture_rejected", False)
            normal_render()

        task._update_render = reentrant_render
        candidate_capture(task)
        check("outer_capture_restored_after_concurrency", restored(task, True, names, items))
        sys.modules.pop(camera_module.__name__)
        if previous_observe is None:
            sys.modules.pop("observe")
        else:
            sys.modules["observe"] = previous_observe
        metrics = [
            json.loads(line)
            for line in (work / "campaign/head_capture_calls.jsonl").read_text().splitlines()
        ]
        check(
            "receipt_no_cache_exact_method_counts",
            all(
                row["cache_used"] is False and row["methods"] == dict.fromkeys(patched_names, 1)
                for row in metrics
            ),
        )
    report = dict(
        scope="Exact_A_head_capture_install_original_method_AST_CPU_buffers_no_SAPIEN",
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        samples=samples,
        delivery=delivery,
        limitations=[
            "Synthetic buffers cannot establish GPU pixel equality or renderer hidden state",
            "get_pcd lies outside supported call closure and still reads original head_camera_id",
            "Single synchronous capture; external concurrent getter consumers unsupported",
            "Actual pixels, calibration, actions, steps and full costs still required",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"])))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
