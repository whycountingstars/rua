import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "runs/A_part_preview_deps_20261209")]
from deployment.local_rua.evaluation.part_metrics import _box_iou, decode_mask  # noqa: E402

RUN = ROOT / "runs/A_part_point_refiner_clean_20261209_v1"


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def matched_ids(report):
    return {
        d["part_annotation_id"]
        for case in report["point"]["cases"]
        for d in case["detections"]
        if d["disposition"] == "hit"
    }


def describe(folder):
    report = json.loads((folder / "score.json").read_bytes())
    return dict(
        parts=report["point"]["overall"]["annotated_parts"],
        hits=report["point"]["overall"]["hits"],
        point_recall=report["point"]["overall"]["point_recall"],
        adjudicable_precision=report["point"]["overall"]["precision_on_adjudicable_detections"],
        known_false_positives=report["point"]["overall"]["known_false_positives"],
        unknown=report["point"]["overall"]["annotation_unknown_detections"],
        parent_hits=report["with_predicted_parent"]["overall"]["hits"],
        first_point_query=report["first_point_query"],
        negatives=report["negatives"],
        latency_s=report["point"]["latency_s"],
        score_sha256=hashlib.sha256((folder / "score.json").read_bytes()).hexdigest(),
        scope=json.loads((folder / "plan.json").read_bytes()).get("latency_scope"),
    )


def main():
    reference = json.loads(
        (ROOT / "runs/A_part_official_test_20261209_v2/manifest.json").read_bytes()
    )
    parents = read(RUN / "test_v2_clean/parent_detections.jsonl")
    total, counts = Counter(), Counter()
    for row in reference["images"]:
        height, width = row["source_image"]["height"], row["source_image"]["width"]
        for part in row["parts"]:
            category = part["category"]
            total[category] += 1
            detected = [
                p
                for p in parents
                if p["image_id"] == row["image_id"]
                and p["confidence"] >= 0.1
                and p["category"] == category.split(":")[0]
            ]
            associated = any(
                _box_iou(p["bbox_xyxy"], part["parent"]["bbox"]) >= 0.5 for p in detected
            )
            counts[f"{category}/parent_iou_covered"] += int(associated)
            joint = decode_mask(part["annotation"]["segmentation"], (height, width)) & decode_mask(
                part["parent"]["segmentation"], (height, width)
            )
            counts[f"{category}/joint_geometry_infeasible"] += int(not joint.any())
    previous = json.loads((RUN / "test_v2_previous/score.json").read_bytes())
    current = json.loads((RUN / "test_v2_clean/score.json").read_bytes())
    a, b = matched_ids(previous), matched_ids(current)
    result = dict(
        date="2026-12-09",
        schema="rua.fast_part_comparison.v1",
        test_v1={
            name: describe(ROOT / "runs/A_part_point_refiner_20261209_v1" / name)
            for name in (
                "test_base_yolo",
                "test_point_yolo",
                "test_official_paco",
                "test_point_gated",
            )
        },
        test_v2={
            name: describe(RUN / name)
            for name in ("test_v2_previous", "test_v2_clean", "test_v2_gate")
        },
        test_v2_paired=dict(
            retained=len(a & b),
            added=len(b - a),
            lost=len(a - b),
            added_ids=sorted(b - a),
            lost_ids=sorted(a - b),
        ),
        parent_coverage_diagnostic=dict(
            total_by_category=total,
            counts=counts,
            interpretation=(
                "GT evaluation only; IoU>=0.5 parent coverage bounds associated localization, "
                "not point-only recall"
            ),
        ),
        trusted_operating_threshold=json.loads((RUN / "calibration/result.json").read_bytes())[
            "selected"
        ],
        broad_90_percent_goal_achieved=False,
        trusted_branch_authorized=False,
        deployed_to_robot=False,
        limits=[
            "still images; no moving robot or online service queue",
            "official pretraining per-image exposure unknown",
            "inference latency excludes loading/disk/digest/network/actions",
            "test groups analyzed after fixed predictions, no longer untouched",
        ],
    )
    (RUN / "comparison.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (RUN / "test_v2_clean/point_score.json").write_text(
        json.dumps(current["point"], indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "test_v2_paired",
                    "parent_coverage_diagnostic",
                    "trusted_operating_threshold",
                )
            }
        )
    )
    report = ROOT / "docs/research/A/local_rua/fast-trusted-part-perception-20261209.zh-CN.md"
    for link in re.findall(r"\]\(([^)]+)\)", report.read_text(encoding="utf-8")):
        assert (report.parent / link).exists(), link


if __name__ == "__main__":
    main()
