import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from segmentation_locator import SegmentationLocator, TargetQuery  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    locator = SegmentationLocator.__new__(SegmentationLocator)
    locator.checkpoint_sha256 = "synthetic_model"
    locator.threshold = 0.05
    right_instance = dict(
        category="bowl", confidence=0.9,
        bbox_xyxy=[60, 20, 80, 40], anchor_xy=[70, 30],
    )
    left_instance = dict(
        category="bowl", confidence=0.9,
        bbox_xyxy=[10, 20, 30, 40], anchor_xy=[20, 30],
    )
    observation = dict(
        frame_id="synthetic_frame", pixel_sha256="synthetic_pixels",
        checkpoint_sha256="synthetic_model", width=100, height=100,
        detections=[right_instance], captured_at_monotonic=1.0,
    )
    cases = []
    for name, detections, query in [
        ("two_instances_no_ordinal", [left_instance, right_instance],
         TargetQuery("bowl_1", "bowl")),
        ("left_detection_missing_rank0", [right_instance], TargetQuery("bowl_1", "bowl", 0)),
        ("left_detection_missing_no_ordinal", [right_instance], TargetQuery("bowl_1", "bowl")),
        ("all_detections_missing", [], TargetQuery("bowl_1", "bowl", 0)),
    ]:
        answer = locator.select(dict(observation, detections=detections), query,
                                "synthetic_frame", "synthetic_pixels")
        cases.append(dict(name=name, answer=answer))
    assert cases[0]["answer"]["selection"]["visibility"] == "unknown"
    assert cases[1]["answer"]["selection"]["anchor_xy_norm"][0] > 0.7
    assert cases[2]["answer"]["selection"]["visibility"] == "visible"
    assert cases[3]["answer"]["selection"]["visibility"] == "unknown"
    assert all(
        not c["answer"]["actionable"] and not c["answer"]["identity_verified"] for c in cases
    )
    report = dict(
        synthetic_only=True, model_calls=0, robot_actions=0, cases=cases,
        conclusion=(
            "Ambiguity among detected instances is rejected, but a missed instance can shift "
            "ordinal0 to the other same-category object. Instance suffix and confidence "
            "cannot recover persistent identity. Keep identity_verified/actionable false."
        ),
        freshness_scope=(
            "Select checks frame/pixel/model equality, not current age; callers must apply "
            "the independent latest-frame/TTL gate before using a result."
        ),
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
