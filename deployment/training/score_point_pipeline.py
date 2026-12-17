import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "runs/A_part_preview_deps_20261209")]
from deployment.local_rua.evaluation.official_part_metrics import negative_summary  # noqa: E402
from deployment.local_rua.evaluation.part_metrics import evaluate, read_jsonl  # noqa: E402


def score(manifest, split, predictions, attempts):
    negatives = {
        (row["image_id"], category)
        for row in manifest["images"]
        for category in row["explicit_negative"]
    }
    point = evaluate(
        manifest,
        split,
        [
            {key: value for key, value in row.items() if key != "parent_bbox_xyxy"}
            for row in predictions
        ],
        attempts,
        0.1,
    )
    parent = evaluate(
        manifest, split, [row for row in predictions if "parent_bbox_xyxy" in row], attempts, 0.1
    )
    selected = defaultdict(list)
    for row in predictions:
        if row["confidence"] >= 0.1:
            selected[(row["image_id"], row["category"])].append(row)
    top = [max(rows, key=lambda row: row["confidence"]) for rows in selected.values()]
    first = evaluate(
        manifest,
        split,
        [{key: value for key, value in row.items() if key != "parent_bbox_xyxy"} for row in top],
        attempts,
        0.1,
    )
    positive = [row for row in first["cases"] if row["annotated_parts"]]

    def query_hits(rows):
        return sum(any(item["disposition"] == "hit" for item in row["detections"]) for row in rows)

    return dict(
        schema="rua.point_pipeline.v1",
        threshold=0.1,
        point=point,
        with_predicted_parent=parent,
        negatives=negative_summary(
            [row for row in point["cases"] if (row["image_id"], row["category"]) in negatives]
        ),
        first_point_query=dict(
            queries=len(positive),
            hits=query_hits(positive),
            by_category={
                category: dict(
                    queries=sum(row["category"] == category for row in positive),
                    hits=query_hits([row for row in positive if row["category"] == category]),
                )
                for category in manifest["classes"]
            },
            interpretation="highest confidence point; any annotated same-class instance counts",
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--split", default="test", choices=["test", "val"])
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    raw = args.manifest.read_bytes()
    report = score(
        json.loads(raw),
        args.split,
        read_jsonl(args.run / "predictions.jsonl"),
        read_jsonl(args.run / "attempts.jsonl"),
    )
    report["sha256"] = dict(
        manifest=hashlib.sha256(raw).hexdigest(),
        **{
            name: hashlib.sha256((args.run / f"{name}.jsonl").read_bytes()).hexdigest()
            for name in ("predictions", "attempts")
        },
    )
    with (args.run / "score.json").open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
    print(
        json.dumps(
            {
                key: report[key]
                if key in ("negatives", "first_point_query")
                else report[key]["overall"]
                for key in ("point", "with_predicted_parent", "negatives", "first_point_query")
            }
        )
    )
