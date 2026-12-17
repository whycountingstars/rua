import argparse
import hashlib
import json
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    for folder in ["images/test", "truth"]:
        (args.out / folder).mkdir(parents=True)
    plan = json.loads((args.previous / "plan.json").read_text())
    plan.update(
        scope=(
            "Fresh synthetic layouts within known development task families; "
            "both cameras, native and 256-downsample RGB"
        ),
        checkpoint_selection="Old task8 validation only; this manifest never train/selection",
        native_and_low_share_geometry=True,
        test_policy="One frozen terminal comparison; subsequent use is development",
    )
    classes = {name: index for index, name in enumerate(plan["classes"])}
    previous = [
        json.loads(line) for line in (args.previous / "manifest.jsonl").read_text().splitlines()
    ]
    previous_hashes = {r["pixel_sha256"] for r in previous}
    collection = json.loads((args.collection / "collection.json").read_text())
    if len(collection) != 3 or any(r["exit_code"] for r in collection):
        raise ValueError("Three complete trajectories required")
    rows = []
    changes = []
    for record in collection:
        source = Path(record["run"])
        config = json.loads((source / "config.json").read_text())
        layout = json.loads((source / "layout.json").read_text())
        distances = [
            float(np.linalg.norm(np.array(i["after"])[:2] - np.array(i["before"])[:2]))
            for i in layout["objects"]
        ]
        if min(distances) < 0.02499:
            raise ValueError("Layout did not change sufficiently")
        frames = defaultdict(list)
        for line in (source / "manifest.jsonl").read_text().splitlines():
            sample = json.loads(line)
            frames[sample["input"]["image"]].append(sample)
        changes.append(
            dict(
                run=source.name,
                shifted_objects=len(distances),
                minimum_commanded_shift_m=min(distances),
                collector_sha256=json.loads((source / "result.json").read_text())[
                    "collector_sha256"
                ],
            )
        )
        for image_path, samples in frames.items():
            first = samples[0]["input"]
            pixels = np.asarray(Image.open(source / image_path).convert("RGB"))
            if hashlib.sha256(pixels.tobytes()).hexdigest() != first["pixel_sha256"]:
                raise ValueError("Source RGB digest mismatch")
            if first["pixel_sha256"] in previous_hashes:
                raise ValueError("Historical duplicate RGB")
            instances = []
            instance_map = np.zeros(pixels.shape[:2], np.uint16)
            for sample in samples:
                annotation = json.loads((source / sample["annotation"]).read_text())
                mask = np.load(source / annotation["mask"], allow_pickle=False)["mask"].astype(bool)
                if (
                    mask.shape != pixels.shape[:2]
                    or mask.sum() != annotation["visible_pixels"]
                    or np.any(instance_map[mask])
                ):
                    raise ValueError("Truth geometry mismatch")
                number = len(instances) + 1
                instance_map[mask] = number
                ys, xs = np.nonzero(mask)
                category = annotation["target_id"].rsplit("_", 1)[0]
                instances.append(
                    dict(
                        target=annotation["target_id"],
                        category=category,
                        class_id=classes[category],
                        mask_id=number,
                        visible_pixels=int(mask.sum()),
                        bbox_xyxy=None
                        if not len(xs)
                        else [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)],
                    )
                )
            stem = source.name + "__" + Path(image_path).stem
            mask_path = f"truth/{stem}.npz"
            np.savez_compressed(args.out / mask_path, instance_map=instance_map)
            for mode in ["native", "low256"]:
                transformed = (
                    pixels
                    if mode == "native"
                    else cv2.resize(
                        cv2.resize(pixels, (256, 256), interpolation=cv2.INTER_AREA),
                        (pixels.shape[1], pixels.shape[0]),
                        interpolation=cv2.INTER_LINEAR,
                    )
                )
                frame_id = stem + "__" + mode
                dest = f"images/test/{frame_id}.jpg"
                Image.fromarray(transformed).save(args.out / dest, quality=85, subsampling=0)
                transmitted = np.asarray(Image.open(args.out / dest).convert("RGB"))
                rows.append(
                    dict(
                        frame_id=frame_id,
                        image=dest,
                        image_sha256=hashlib.sha256((args.out / dest).read_bytes()).hexdigest(),
                        pixel_sha256=hashlib.sha256(transmitted.tobytes()).hexdigest(),
                        width=pixels.shape[1],
                        height=pixels.shape[0],
                        mask=mask_path,
                        split="test",
                        split_group=source.name,
                        scene_signature=source.name,
                        base_task_family=samples[0]["split_group"],
                        camera=first["camera"],
                        instances=instances,
                        mode=mode,
                        frame_step=first["frame_id"],
                        primary_target=config["target"],
                        layout_seed=layout["seed"],
                        scope=(
                            "Low256 retains high-resolution scoring masks/visible denominator; "
                            "lost visual detail not excluded"
                        ),
                    )
                )
    if len({r["frame_id"] for r in rows}) != len(rows):
        raise ValueError("Frame identifier collision")
    (args.out / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2))
    audit = dict(
        frames=len(rows),
        split_frames=dict(Counter(r["split"] for r in rows)),
        layouts=changes,
        visible_queries=sum(i["visible_pixels"] > 0 for r in rows for i in r["instances"]),
        model_calls=0,
        remote_reuse_static_files=[],
        new_scene_families=False,
        collection_provenance_note=(
            "Collector gained settled-position logging during collection; "
            "initial plan and per-run reported hashes preserved; "
            "initial per-object positions also present in annotations."
        ),
        manifest_sha256=hashlib.sha256((args.out / "manifest.jsonl").read_bytes()).hexdigest(),
    )
    (args.out / "audit.json").write_text(json.dumps(audit, indent=2))
    files = [p for p in args.out.rglob("*") if p.is_file()]
    chunks, current, size = [], [], 0
    for path in files:
        if current and size + path.stat().st_size > 2_000_000:
            chunks.append(current)
            current, size = [], 0
        current.append(path)
        size += path.stat().st_size
    if current:
        chunks.append(current)
    parts = []
    for index, chunk in enumerate(chunks):
        path = args.out / f"part_{index:03}.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for source in chunk:
                archive.add(source, arcname=source.relative_to(args.out))
        parts.append(
            dict(
                name=path.name,
                size=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )
    (args.out / "parts.json").write_text(json.dumps(parts, indent=2))
    print(json.dumps(dict(**audit, parts=len(parts), bytes=sum(p["size"] for p in parts))))


if __name__ == "__main__":
    main()
