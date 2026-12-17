import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/hybrid"))
from onnx_locator import OnnxLocator  # noqa: E402
from visual_goal_verifier import check_goal  # noqa: E402

CASES = [
    (1, "alphabet soup can", "fail"),
    (2, "alphabet soup can", "pass"),
    (3, "cream cheese box", "fail"),
    (4, "cream cheese box", "pass"),
]
ALIASES = {"alphabet soup can": "alphabet_soup", "cream cheese box": "cream_cheese"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    profile = json.loads((ROOT / "deployment/hybrid/profile.json").read_text(encoding="utf-8"))
    detector = OnnxLocator(
        ROOT / profile["locator_relative_to_project"],
        profile["locator_sha256"],
        ROOT / "runs/A_hybrid_20261204_ort_deps",
    )
    rows = []
    inference = []
    for index, (frame, target, expected) in enumerate(CASES):
        path = ROOT / f"runs/A_stage_demo_20261208_v1/normal/keyframe_{frame:02d}.png"
        with Image.open(path) as canvas:
            images = [
                np.asarray(canvas.crop(box).resize((640, 640)))
                for box in ((0, 48, 256, 304), (256, 48, 512, 304))
            ]
        views = []
        for name, image in zip(("agentview", "wrist"), images, strict=True):
            prediction = detector.observe(image, f"replay_{index}_{name}", 0.0)
            inference.append(prediction["model_pipeline_s"])
            views.append({"name": name, "capture": None, "detections": prediction["detections"]})
        reference = "basket"
        goal = dict(
            target=target,
            appearance=ALIASES.get(target, target),
            relation="inside",
            reference=reference,
            reference_appearance=reference,
            completion_cue="target released",
            assertion=f"The {target} is inside the basket and released.",
        )
        result = check_goal(goal, views, detector.names.values(), gripper_open=True)
        row = dict(frame=frame, expected=expected, goal=goal, result=result)
        rows.append(row)
        print(json.dumps(row), flush=True)
    report = dict(
        count=len(rows),
        correct=sum(r["result"]["status"] == r["expected"] for r in rows),
        cases=rows,
        robot_actions=0,
        token_usage="not_applicable",
        detector_model="YOLO11s-seg-r2-ONNX-CPU",
        detector_calls=len(inference),
        detector_total_s=sum(inference),
        detector_mean_s=sum(inference) / len(inference),
        scope="Four historical RGB views from one scripted episode; geometry-only replay",
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
