import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from dataset import mask_geometry, pixel_hash, read_jsonl, validate_groups, write_json, write_jsonl
from PIL import Image, ImageDraw, ImageEnhance

VARIANTS = ("clean", "shift", "zoom", "partial_occlusion", "full_occlusion", "dim")


def warp_array(array, side, scale, tx, ty, *, mask=False, depth=False):
    image = Image.fromarray(array.astype(np.uint8) * 255 if mask else array)
    coefficients = (1 / scale, 0, -tx / scale, 0, 1 / scale, -ty / scale)
    warped = image.transform(
        (side, side),
        Image.Transform.AFFINE,
        coefficients,
        resample=Image.Resampling.NEAREST if mask or depth else Image.Resampling.BILINEAR,
        fillcolor=0 if mask else float("nan") if depth else (38, 42, 47),
    )
    result = np.asarray(warped).copy()
    return result > 0 if mask else result


def apply_variant(rgb, depth, masks, variant, side, seed):
    rng = np.random.default_rng(seed)
    height, width = rgb.shape[:2]
    if height != width:
        raise ValueError("Current augmentation requires square source images")
    base_scale = side / width
    zoom = 1.65 if variant == "zoom" else 0.9 if variant == "shift" else 1.0
    scale = base_scale * zoom
    tx = side * (1 - zoom) / 2
    ty = side * (1 - zoom) / 2
    if variant == "shift":
        tx += float(rng.uniform(-0.09, 0.09)) * side
        ty += float(rng.uniform(-0.09, 0.09)) * side
    image = warp_array(rgb, side, scale, tx, ty)
    warped_depth = warp_array(depth.astype(np.float32), side, scale, tx, ty, depth=True)
    warped_masks = {
        key: warp_array(mask, side, scale, tx, ty, mask=True) for key, mask in masks.items()
    }
    operations = dict(scale=scale, tx=tx, ty=ty, variant=variant, seed=seed)
    if variant in {"partial_occlusion", "full_occlusion"}:
        choices = [
            key
            for key in ("alphabet_soup_1", "milk_1", "porcelain_mug_1")
            if key in warped_masks and warped_masks[key].any()
        ]
        choices = choices or [key for key, mask in warped_masks.items() if mask.any()]
        if choices:
            focus = choices[int(rng.integers(len(choices)))]
            rows, cols = np.nonzero(warped_masks[focus])
            x0, y0, x1, y1 = (
                int(cols.min()),
                int(rows.min()),
                int(cols.max() + 1),
                int(rows.max() + 1),
            )
            if variant == "partial_occlusion":
                x1 = min(x1, x0 + max(1, int((x1 - x0) * 0.55)))
            else:
                x0, y0, x1, y1 = (
                    max(0, x0 - 2),
                    max(0, y0 - 2),
                    min(side, x1 + 2),
                    min(side, y1 + 2),
                )
            image[y0:y1, x0:x1] = [69, 73, 78]
            warped_depth[y0:y1, x0:x1] = np.nan
            for mask in warped_masks.values():
                mask[y0:y1, x0:x1] = False
            operations["occluder_xyxy"] = [x0, y0, x1, y1]
            operations["focus_target"] = focus
    if variant == "dim":
        image = np.asarray(ImageEnhance.Brightness(Image.fromarray(image)).enhance(0.55))
        operations["brightness_factor"] = 0.55
    transform = np.array([[scale, 0, tx], [0, scale, ty], [0, 0, 1]], dtype=float)
    return image, warped_depth, warped_masks, transform, operations


def build(sources, out, side, splits=None):
    samples = []
    for source in sources:
        for row in read_jsonl(source / "manifest.jsonl"):
            if splits is None or row["split"] in splits:
                samples.append((source, row))
    validate_groups([row for _, row in samples])
    grouped = defaultdict(list)
    for source, row in samples:
        grouped[(source, row["input"]["image"])].append(row)
    out.mkdir(parents=True, exist_ok=False)
    for folder in ("inputs", "labels", "previews"):
        (out / folder).mkdir()
    rows, image_records = [], []
    for (source, source_image), group in sorted(grouped.items(), key=lambda item: str(item[0])):
        with Image.open(source / source_image) as image:
            rgb = np.asarray(image.convert("RGB"))
        first = group[0]["input"]
        if pixel_hash(rgb) != first["pixel_sha256"]:
            raise ValueError("Source RGB hash mismatch")
        labels = {
            r["input"]["target_id"]: json.loads((source / r["annotation"]).read_text())
            for r in group
        }
        masks = {
            key: np.load(source / value["mask"], allow_pickle=False)["mask"].astype(bool)
            for key, value in labels.items()
        }
        geometry = json.loads((source / first["geometry"]).read_text())
        depth = np.load(source / first["depth"], allow_pickle=False)["depth_m"]
        for variant in VARIANTS:
            digest = hashlib.sha256((first["pixel_sha256"] + variant).encode()).hexdigest()
            seed = int(digest[:8], 16)
            image, metric_depth, new_masks, transform, operations = apply_variant(
                rgb, depth, masks, variant, side, seed
            )
            frame = "aug_" + digest[:20]
            image_path = f"inputs/{frame}.png"
            Image.fromarray(image).save(out / image_path)
            np.savez_compressed(out / f"inputs/{frame}_depth.npz", depth_m=metric_depth)
            adjusted_geometry = dict(geometry)
            adjusted_geometry["intrinsic_K"] = (
                transform @ np.array(geometry["intrinsic_K"])
            ).tolist()
            adjusted_geometry["resampled_geometry"] = True
            write_json(out / f"inputs/{frame}_geometry.json", adjusted_geometry)
            preview = Image.fromarray(image)
            draw = ImageDraw.Draw(preview)
            for sample in group:
                target = sample["input"]["target_id"]
                mask, original = new_masks[target], labels[target]
                bbox, anchor = mask_geometry(mask)
                annotation = f"labels/{frame}_{target}.json"
                mask_path = f"labels/{frame}_{target}.npz"
                np.savez_compressed(out / mask_path, mask=mask)
                count = int(mask.sum())
                label = dict(
                    schema="rua.perception.label.v1",
                    target_id=target,
                    in_scene=original["in_scene"],
                    visible_pixels=count,
                    visibility="visible"
                    if count
                    else "unknown"
                    if original["in_scene"]
                    else "absent",
                    bbox_xyxy_norm=bbox,
                    anchor_xy_norm=anchor,
                    mask=mask_path,
                    pixel_sha256=pixel_hash(image),
                    native_success=original["native_success"],
                    temporal_state="unlabelled",
                    source="aligned_rgb_mask_affine_synthetic_augmentation",
                    variant=variant,
                    retained_pixels_over_transformed_source=None,
                    tiny_target_exclude_from_sft=0 < count < 20,
                    original_annotation=str((source / sample["annotation"]).absolute()),
                )
                write_json(out / annotation, label)
                data = dict(sample["input"])
                data.update(
                    image=image_path,
                    pixel_sha256=pixel_hash(image),
                    width=side,
                    height=side,
                    depth=f"inputs/{frame}_depth.npz",
                    geometry=f"inputs/{frame}_geometry.json",
                )
                rows.append(
                    dict(
                        schema="rua.perception.sample.v1",
                        sample_id=sample["sample_id"] + "_" + variant,
                        episode_id=sample["episode_id"] + "_" + variant,
                        split_group=sample["split_group"],
                        split=sample["split"],
                        input=data,
                        annotation=annotation,
                        source_pixel_sha256=first["pixel_sha256"],
                        variant=variant,
                    )
                )
                if bbox:
                    xy = [bbox[0] * side, bbox[1] * side, bbox[2] * side, bbox[3] * side]
                    draw.rectangle(xy, outline="lime")
                    draw.text((xy[0], max(0, xy[1] - 10)), target, fill="lime")
            preview.save(out / f"previews/{frame}.png")
            image_records.append(
                dict(
                    frame=frame,
                    image=image_path,
                    source_image=str((source / source_image).absolute()),
                    source_pixel_sha256=first["pixel_sha256"],
                    split=group[0]["split"],
                    operations=operations,
                )
            )
    validate_groups(rows)
    write_jsonl(out / "manifest.jsonl", rows)
    write_jsonl(out / "augmentation.jsonl", image_records)
    result = dict(
        status="passed",
        source_images=len(grouped),
        augmented_images=len(image_records),
        samples=len(rows),
        splits=dict(Counter(row["split"] for row in rows)),
        variants=list(VARIANTS),
        side=side,
        training_started=False,
        training_ready=False,
        source_runs=[str(s.absolute()) for s in sources],
        limitations=[
            "affine/brightness/opaque occlusion variants are correlated, not independent scenes",
            "occluders are synthetic image operations, not MuJoCo contact/dynamics",
            "depth inside opaque patches is NaN; geometry is resampled, not precision-validated",
            "variants retain original task split; no old pixels or labels overwritten",
        ],
    )
    write_json(out / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--side", type=int, default=256)
    parser.add_argument("--splits", nargs="+", choices=("train", "validation", "test"))
    args = parser.parse_args()
    if args.side < 32:
        parser.error("side must be >=32")
    print(json.dumps(build(args.sources, args.out, args.side, args.splits), indent=2))


if __name__ == "__main__":
    main()
