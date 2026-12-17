import argparse
import cProfile
import hashlib
import importlib
import importlib.metadata
import io
import json
import pstats
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    started = time.perf_counter()
    validate = importlib.import_module("validate")
    perception = importlib.import_module("perception_frozen")
    import numpy as np
    from PIL import Image

    import_seconds = time.perf_counter() - started
    rows = []
    for skill in sorted(args.inputs.iterdir()):
        code = args.source / "frozen_skills" / skill.name / "perception.py"
        if not code.is_file():
            continue
        started = time.perf_counter()
        detect = validate.load_perception(code.read_text("utf-8"), perception.world_points)
        load_seconds = time.perf_counter() - started
        for rgb_file in sorted(skill.glob("campaign/evidence/*/observation_00/rgb.png")):
            observation = rgb_file.parent
            rgb = np.asarray(Image.open(rgb_file).convert("RGB"))
            depth = np.load(observation / "depth_mm.npy", allow_pickle=False)
            calibration = json.loads((observation / "calibration.json").read_bytes())
            profile = cProfile.Profile()
            started = time.perf_counter()
            output = profile.runcall(detect, rgb, depth, calibration)
            first_seconds = time.perf_counter() - started
            started = time.perf_counter()
            repeated = detect(rgb, depth, calibration)
            second_seconds = time.perf_counter() - started
            stream = io.StringIO()
            pstats.Stats(profile, stream=stream).sort_stats("cumulative").print_stats(18)
            name = skill.name + "_" + observation.parent.name
            (args.out / (name + ".profile.txt")).write_text(stream.getvalue(), encoding="utf-8")
            rows.append(
                dict(
                    skill=skill.name,
                    observation=str(observation),
                    source_sha256=hashlib.sha256(code.read_bytes()).hexdigest(),
                    input_sha256={
                        file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                        for file in (
                            rgb_file,
                            observation / "depth_mm.npy",
                            observation / "calibration.json",
                        )
                    },
                    loader_seconds=load_seconds,
                    first_profiled_seconds=first_seconds,
                    repeat_unprofiled_seconds=second_seconds,
                    repeated_result_exact=json.dumps(output, sort_keys=True)
                    == json.dumps(repeated, sort_keys=True),
                    output=output,
                )
            )
    report = dict(
        scope="actual_original_detect_CPU_on_recorded_development_inputs_no_model_no_robot",
        python=sys.version,
        packages={
            name: importlib.metadata.version(name)
            for name in ("numpy", "scipy", "scikit-learn", "Pillow")
        },
        import_seconds=import_seconds,
        observations=rows,
        clip_instance_created=perception._CLIP is not None,
        limits=[
            "Windows local CPU timing is not remote observe or robot total time",
            "Rendering/imports/file-write costs outside detect are not measured here",
            "Profiled and unprofiled timings have different instrumentation overhead",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                observations=len(rows),
                import_seconds=import_seconds,
                detector_seconds=[row["repeat_unprofiled_seconds"] for row in rows],
                exact_repeats=all(row["repeated_result_exact"] for row in rows),
                clip_instance_created=report["clip_instance_created"],
            )
        )
    )


if __name__ == "__main__":
    main()
