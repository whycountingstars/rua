import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "runs/A_part_preview_deps_20261209")]
from deployment.local_rua.evaluation.part_metrics import evaluate  # noqa: E402

OUT = ROOT / "runs/A_parent_model_m_20261209_v1/calibration_v2"


def lower_bound(hits, n):
    if not n:
        return 0
    z = 1.959963984540054
    p = hits / n
    return (p + z * z / (2 * n) - z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (
        1 + z * z / n
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out = args.out or OUT
    out.mkdir(exist_ok=False)
    run = args.run or ROOT / "runs/A_parent_model_m_20261209_v1/internal_pipeline"
    manifest_path = ROOT / "runs/A_parent_selection_20261209_v1/manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest = {**manifest, "schema": "rua.paco_part_pilot.v1"}
    predictions = [
        json.loads(line) for line in (run / "predictions.jsonl").read_bytes().splitlines()
    ]
    attempts = [json.loads(line) for line in (run / "attempts.jsonl").read_bytes().splitlines()]
    plan = json.loads((run / "plan.json").read_bytes())
    grid = []
    for parent_threshold in (0.1, 0.25, 0.5, 0.75):
        for threshold in (0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.97, 0.99, 0.995, 0.999):
            accepted = [
                row
                for row in predictions
                if row["confidence"] >= threshold
                and row.get("parent_confidence", 0) >= parent_threshold
            ]
            report = evaluate(manifest, "train", accepted, attempts, 0.1)
            hits = report["overall"]["hits"]
            n = len(accepted)
            grid.append(
                dict(
                    threshold=threshold,
                    parent_threshold=parent_threshold,
                    accepted=n,
                    hits=hits,
                    unknown=report["overall"]["annotation_unknown_detections"],
                    conservative_precision=hits / n if n else None,
                    wilson95_lower=lower_bound(hits, n),
                    localization_coverage=report["overall"]["point_recall"],
                )
            )
    eligible = [row for row in grid if row["accepted"] >= 30 and row["wilson95_lower"] >= 0.9]
    result = dict(
        selected=max(eligible, key=lambda row: row["hits"]) if eligible else None,
        checkpoint_sha256=plan["checkpoint_sha256"],
        detector_sha256=plan["yolo_sha256"],
        detector_size=plan["detector_size"],
        detector_half=plan["detector_half"],
        grid=grid,
        manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        split="training/internal_selection",
        test_used_for_threshold_selection=False,
        rule=(
            "maximize hits among fixed grid with >=30 accepted and Wilson95 lower>=.9; "
            "unknown counted unproven"
        ),
        caveat=(
            "same internal set reused for model selection and threshold search; "
            "descriptive bound, no independent risk guarantee"
        ),
        manifest_schema_conversion="expanded train rows preserved; schema adapted to fixed scorer",
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    (out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (out / "source.py").write_bytes(Path(__file__).read_bytes())
    print(
        json.dumps(
            dict(
                selected=result["selected"],
                best=sorted(grid, key=lambda r: r["wilson95_lower"], reverse=True)[:3],
            )
        )
    )


if __name__ == "__main__":
    main()
