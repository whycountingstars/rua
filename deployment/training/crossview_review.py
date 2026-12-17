import argparse
import json
import sys
from pathlib import Path

import numpy as np
from reliability_score import mask_anchor, score_frame, summarize

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from crossview_geometry import reproject_semantics  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    prepared = [json.loads(s) for s in (args.prepared / "manifest.jsonl").read_text().splitlines()]
    prepared = [r for r in prepared if r["split"] == "validation"]
    sources = {}
    for record in json.loads((args.collection / "collection.json").read_text()):
        if record["split"] != "validation":
            continue
        root = Path(record["run"])
        for line in (root / "manifest.jsonl").read_text().splitlines():
            sample = json.loads(line)
            frame_id = root.name + "__" + Path(sample["input"]["image"]).stem
            sources[frame_id] = (root, sample["input"])
    classes = json.loads((args.prepared / "plan.json").read_text())["classes"]
    classes_index = {name: i + 1 for i, name in enumerate(classes)}
    detections = {
        r["frame_id"]: r
        for r in map(
            json.loads, (args.predictions / "validation_detections.jsonl").read_text().splitlines()
        )
    }
    lookup = {(r["frame_step"], r["camera"]): r for r in prepared}
    results = []
    all_details = []
    all_predictions = []
    for tolerance in [0.003, 0.01, 0.02]:
        details = []
        negatives = []
        for row in prepared:
            if detections[row["frame_id"]]["image_sha256"] != row["image_sha256"]:
                raise ValueError("Prediction/image mismatch")
            primary_camera = row["camera"] == "agentview"
            opposite = "robot0_eye_in_hand" if primary_camera else "agentview"
            other = lookup.get((row["frame_step"], opposite))
            selected = [
                d for d in detections[row["frame_id"]]["detections"] if d["confidence"] >= 0.05
            ]
            if other is not None:
                target_root, target_input = sources[row["frame_id"]]
                source_root, source_input = sources[other["frame_id"]]
                if target_input["simulation_time_s"] != source_input["simulation_time_s"]:
                    raise ValueError("Unsynchronized cameras")
                source_labels = np.load(
                    args.predictions / f"{other['frame_id']}.npz", allow_pickle=False
                )["classes"]
                source_depth = np.load(source_root / source_input["depth"], allow_pickle=False)[
                    "depth_m"
                ]
                target_depth = np.load(target_root / target_input["depth"], allow_pickle=False)[
                    "depth_m"
                ]
                source_geo = json.loads((source_root / source_input["geometry"]).read_text())
                target_geo = json.loads((target_root / target_input["geometry"]).read_text())
                projected = reproject_semantics(
                    source_labels, source_depth, source_geo, target_depth, target_geo, tolerance
                )
                found = {d["category"] for d in selected}
                for category in classes:
                    if category in found:
                        continue
                    mask = projected == classes_index[category]
                    anchor = mask_anchor(mask)
                    if anchor is None:
                        continue
                    ys, xs = np.nonzero(mask)
                    selected.append(
                        dict(
                            category=category,
                            confidence=0.05,
                            anchor_xy=anchor,
                            bbox_xyxy=[
                                int(xs.min()),
                                int(ys.min()),
                                int(xs.max() + 1),
                                int(ys.max() + 1),
                            ],
                            origin="opposite_camera_rgbd_projection",
                        )
                    )
            truth = np.load(args.prepared / row["mask"], allow_pickle=False)["instance_map"]
            scored = score_frame(row, truth, selected, 0.05)
            for detail in scored:
                detail["tolerance_m"] = tolerance
                detail["primary"] = detail["target"] == row["primary_target"]
            details.extend(scored)
            present = {i["category"] for i in row["instances"]}
            negatives.append(
                dict(
                    frame_id=row["frame_id"],
                    tolerance_m=tolerance,
                    absent_categories=sorted({d["category"] for d in selected} - present),
                    false_visible=sum(
                        not i["visible_pixels"]
                        and i["category"] in {d["category"] for d in selected}
                        for i in row["instances"]
                    ),
                )
            )
            all_predictions.append(
                dict(
                    frame_id=row["frame_id"],
                    image_sha256=row["image_sha256"],
                    tolerance_m=tolerance,
                    detections=selected,
                )
            )
        summary = summarize(details)
        results.append(
            dict(
                tolerance_m=tolerance,
                all=summary,
                primary=summarize([d for d in details if d["primary"]]),
                absent_frames=sum(bool(n["absent_categories"]) for n in negatives),
                false_visible=sum(n["false_visible"] for n in negatives),
            )
        )
        all_details.extend(details)
    (args.out / "summary.json").write_text(
        json.dumps(
            dict(
                results=results,
                scope="Old task8 development only; RGB-D multi-view, not RGB-only or 4B",
            ),
            indent=2,
        )
    )
    (args.out / "details.json").write_text(json.dumps(all_details, indent=2))
    (args.out / "predictions.jsonl").write_text(
        "".join(json.dumps(p) + "\n" for p in all_predictions)
    )
    print(
        json.dumps(
            [
                dict(
                    tolerance=r["tolerance_m"],
                    hits=r["all"]["hits"],
                    wrist=r["all"]["breakdown"]["camera"]["robot0_eye_in_hand"]["hits"],
                    primary=r["primary"]["hits"],
                    false_visible=r["false_visible"],
                    absent_frames=r["absent_frames"],
                )
                for r in results
            ]
        )
    )


if __name__ == "__main__":
    main()
