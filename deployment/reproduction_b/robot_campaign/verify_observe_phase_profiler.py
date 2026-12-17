import argparse
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

from profile_observe_phases import install


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    import numpy as np
    from PIL import Image

    observe = importlib.import_module("observe")
    validate = importlib.import_module("validate")
    checks = []

    def check(name, condition):
        checks.append(dict(name=name, passed=bool(condition)))

    def assignment(crops, role_names):
        names = sorted(role_names)
        return dict(zip(names, range(len(names)), strict=True)), dict.fromkeys(names, 0.5)

    base_observe = observe.observe
    for skill in sorted(args.inputs.iterdir()):
        source = args.source / "frozen_skills" / skill.name / "perception.py"
        if not source.exists():
            continue
        detect = validate.load_perception(source.read_text("utf-8"), observe.pf.world_points)
        for image in sorted(skill.glob("campaign/evidence/*/observation_00/rgb.png")):
            folder = image.parent
            rgb = np.asarray(Image.open(image).convert("RGB"))
            depth = np.load(folder / "depth_mm.npy", allow_pickle=False)
            cal = json.loads((folder / "calibration.json").read_bytes())
            components, _ = detect(rgb, depth, cal)
            names = {str(index): "fixture" for index in range(len(components))}
            name = skill.name + "_" + folder.parent.name
            capture_count = 0

            def capture(task, rgb=rgb, depth=depth, cal=cal):
                nonlocal capture_count
                capture_count += 1
                return rgb, depth, cal

            with (
                patch.object(observe, "capture", capture),
                patch.object(observe.pf, "assign_roles", assignment),
            ):
                expected = base_observe(None, detect, names, args.out / name / "original")
                install(args.out / name / "profile")
                actual = observe.observe(None, detect, names, args.out / name / "profiled")
                observe.observe = base_observe
                check(name + ":exact_output", expected == actual)
                check(name + ":one_capture_per_call", capture_count == 2)
                check(
                    name + ":restored_functions",
                    observe.capture is capture and observe.pf.assign_roles is assignment,
                )
                row = json.loads((args.out / name / "profile/observe_phases.jsonl").read_bytes())
                check(
                    name + ":all_three_phases",
                    {value["phase"] for value in row["phases"]}
                    == {
                        "capture_including_render_camera_and_readback",
                        "detect",
                        "assignment_including_lazy_model_load",
                    },
                )

    check("recorded_observations_exercised", len(checks) >= 4)

    def fail(task):
        raise ValueError("recorded_fixture_capture_error")

    with (
        patch.object(observe, "capture", fail),
        patch.object(observe.pf, "assign_roles", assignment),
    ):
        install(args.out / "exception_profile")
        error = None
        try:
            observe.observe(None, None, {})
        except ValueError as exc:
            error = str(exc)
        check(
            "capture_error_propagated_restored",
            error == "recorded_fixture_capture_error"
            and observe.capture is fail
            and observe.pf.assign_roles is assignment,
        )
        observe.observe = base_observe
    report = dict(
        scope="CPU_original_observe_recorded_RGBD_original_detect_fixture_assignment_no_model_or_robot",
        checks=checks,
        all_checks_passed=all(row["passed"] for row in checks),
        clip_instance_created=observe.pf._CLIP is not None,
        limits=[
            "Rendering/GPU not exercised; no robot speed conclusion",
            "Single synchronous worker only; not a thread-safe global profiler",
            "Host phase timings can include asynchronous work from preceding phases",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"])))


if __name__ == "__main__":
    main()
