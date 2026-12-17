import argparse
import hashlib
import json
import shutil
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--static-prepared", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    for split in ["train", "validation", "test"]:
        (args.out / "images" / split).mkdir(parents=True)
        (args.out / "labels" / split).mkdir(parents=True)
    (args.out / "truth").mkdir()
    plan = json.loads((args.static_prepared / "plan.json").read_text())
    collection_plan = json.loads((args.dynamic / "plan.json").read_text())
    plan.update(collection_plan["training_recipe"])
    plan["epochs"] = 24
    plan["confidence_grid"] = collection_plan["training_recipe"]["threshold_grid"]
    plan["r2_source_plan"] = collection_plan
    plan["checkpoint_selection"] = (
        "Every fourth epoch validation: maximize minimum(all-object rate, target rate), "
        "then sum rates, then fewer absent-class FPs, then higher threshold"
    )
    plan["training_frame_sampling"] = (
        "Keep dynamic frames with frame_id modulo16=0 plus every event frame; "
        "static train all840 replay. All validation/test frames retained."
    )
    plan["model_checkpoint_sha256"] = (
        "3f691d32c29151aed1a4ef71dc58c743a512b208ef1762cc5851b2d4dd9791e8"
    )
    plan["static_test_used_for_selection"] = False
    plan["historical_task8_split_note"] = (
        "Old hash-bucket test family is now development validation only; "
        "never trained. New terminal task9 seed37 dynamic trajectory remains separate."
    )
    plan["jpeg_quality"] = 85
    plan["jpeg_subsampling"] = 0
    classes = {name: index for index, name in enumerate(plan["classes"])}
    rows = []
    collection = json.loads((args.dynamic / "collection.json").read_text())
    if len(collection) != len(collection_plan["jobs"]) or any(r["exit_code"] for r in collection):
        raise ValueError("Incomplete dynamic collection")
    for record in collection:
        root = Path(record["run"])
        split = record["split"]
        config = json.loads((root / "config.json").read_text())
        samples = load_jsonl(root / "manifest.jsonl")
        frames = defaultdict(list)
        for sample in samples:
            frames[sample["input"]["image"]].append(sample)
        for image, samples in sorted(frames.items()):
            frame = root.name + "__" + Path(image).stem
            reference = samples[0]
            labels = [json.loads((root / s["annotation"]).read_text()) for s in samples]
            primary = next(label for label in labels if label["target_id"] == config["target"])
            if (
                split == "train"
                and reference["input"]["frame_id"] % 16 != 0
                and not primary.get("temporal", {}).get("events")
            ):
                continue
            image_path = f"images/{split}/{frame}.jpg"
            Image.open(root / image).convert("RGB").save(
                args.out / image_path, quality=85, subsampling=0
            )
            transmitted_pixels = np.asarray(Image.open(args.out / image_path).convert("RGB"))
            h, w = reference["input"]["height"], reference["input"]["width"]
            instance_map = np.zeros((h, w), dtype=np.uint16)
            instances = []
            polygons = []
            for label in labels:
                category = label["target_id"].rsplit("_", 1)[0]
                mask = np.load(root / label["mask"], allow_pickle=False)["mask"].astype(bool)
                if mask.shape != (h, w) or int(mask.sum()) != label["visible_pixels"]:
                    raise ValueError("Mask alignment changed")
                number = len(instances) + 1
                if np.any(instance_map[mask]):
                    raise ValueError("Instance masks overlap")
                instance_map[mask] = number
                ys, xs = np.nonzero(mask)
                bbox = (
                    None
                    if not len(xs)
                    else [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)]
                )
                instances.append(
                    dict(
                        target=label["target_id"],
                        category=category,
                        class_id=classes[category],
                        mask_id=number,
                        visible_pixels=int(mask.sum()),
                        bbox_xyxy=bbox,
                    )
                )
                contours, _ = cv2.findContours(
                    mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
                )
                if contours:
                    contour = max(contours, key=cv2.contourArea).reshape(-1, 2)
                    if len(contour) >= 3:
                        xy = (contour / [w, h]).reshape(-1)
                        polygons.append(
                            str(classes[category]) + " " + " ".join(f"{v:.6f}" for v in xy)
                        )
            mask_path = f"truth/{frame}.npz"
            np.savez_compressed(args.out / mask_path, instance_map=instance_map)
            (args.out / f"labels/{split}/{frame}.txt").write_text("\n".join(polygons) + "\n")
            rows.append(
                dict(
                    frame_id=frame,
                    image=image_path,
                    image_sha256=hashlib.sha256((args.out / image_path).read_bytes()).hexdigest(),
                    pixel_sha256=hashlib.sha256(transmitted_pixels.tobytes()).hexdigest(),
                    original_pixel_sha256=reference["input"]["pixel_sha256"],
                    width=w,
                    height=h,
                    mask=mask_path,
                    split=split,
                    split_group=reference["split_group"],
                    scene_signature=reference["split_group"],
                    camera=reference["input"]["camera"],
                    instances=instances,
                    primary_target=config["target"],
                    temporal_truth=primary.get("temporal", {}),
                    frame_step=reference["input"]["frame_id"],
                    source="dynamic_full_objects",
                )
            )
    for row in load_jsonl(args.static_prepared / "manifest.jsonl"):
        if row["split"] != "train":
            continue
        row["primary_target"] = None
        row["source"] = "static_train_replay"
        rows.append(row)
        for relative in [
            row["image"],
            row["mask"],
            row["image"].replace("images/", "labels/").replace(".jpg", ".txt"),
        ]:
            shutil.copyfile(args.static / relative, args.out / relative)
    seen_groups, seen_pixels = {}, {}
    frame_ids = set()
    positives = {s: Counter() for s in ["train", "validation", "test"]}
    for row in rows:
        if row["frame_id"] in frame_ids:
            raise ValueError("Duplicate frame identifier")
        frame_ids.add(row["frame_id"])
        for index, key in [(seen_groups, row["split_group"]), (seen_pixels, row["pixel_sha256"])]:
            if index.setdefault(key, row["split"]) != row["split"]:
                raise ValueError("Cross-split family/pixel leak")
        for item in row["instances"]:
            if item["visible_pixels"]:
                positives[row["split"]][item["category"]] += 1
    for split in ["validation", "test"]:
        if set(positives[split]) - set(positives["train"]):
            raise ValueError("Missing train category coverage")
    (args.out / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    report = dict(
        frames=len(rows),
        split_frames=dict(Counter(r["split"] for r in rows)),
        positive_queries=positives,
        primary_visible={
            s: sum(
                i["target"] == r["primary_target"] and i["visible_pixels"] > 0
                for r in rows
                if r["split"] == s
                for i in r["instances"]
            )
            for s in ["train", "validation", "test"]
        },
        source_dynamic_plan_sha256=hashlib.sha256(
            (args.dynamic / "plan.json").read_bytes()
        ).hexdigest(),
        model_inputs="RGB only; primary target IDs and simulator labels are scoring-only",
        old_failed_dynamic_task3_in_train=False,
    )
    (args.out / "audit.json").write_text(json.dumps(report, indent=2))
    static_files = set()
    for row in rows:
        if row["source"] == "static_train_replay":
            static_files.update(
                [
                    row["image"],
                    row["mask"],
                    row["image"].replace("images/", "labels/").replace(".jpg", ".txt"),
                ]
            )
    report["remote_reuse_static_files"] = sorted(static_files)
    (args.out / "audit.json").write_text(json.dumps(report, indent=2))
    files = [
        p
        for p in args.out.rglob("*")
        if p.is_file() and str(p.relative_to(args.out)).replace("\\", "/") not in static_files
    ]
    chunks = []
    current = []
    size = 0
    for p in files:
        if current and size + p.stat().st_size > 2_000_000:
            chunks.append(current)
            current = []
            size = 0
        current.append(p)
        size += p.stat().st_size
    if current:
        chunks.append(current)
    parts = []
    for index, members in enumerate(chunks):
        path = args.out / f"part_{index:03}.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for p in members:
                archive.add(p, arcname=p.relative_to(args.out))
        parts.append(
            dict(
                name=path.name,
                size=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )
    (args.out / "parts.json").write_text(json.dumps(parts, indent=2))
    print(json.dumps(dict(**report, parts=len(parts), bytes=sum(p["size"] for p in parts))))


if __name__ == "__main__":
    main()
