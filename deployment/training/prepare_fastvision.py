import argparse
import hashlib
import io
import json
import tarfile
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--input-side", type=int, default=384)
    parser.add_argument("--jpeg-quality", type=int)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    image_dir = args.out / "images"
    image_dir.mkdir()
    records = {
        s: [
            json.loads(line)
            for line in (args.plan / (s + ".jsonl")).read_text(encoding="utf-8").splitlines()
        ]
        for s in ("train", "validation", "test")
    }
    images, masks = {}, {}
    packed = {}
    for split, rows in records.items():
        packed[split] = []
        for row in rows:
            source = Path(row["source"])
            label = json.loads((source / row["annotation"]).read_text(encoding="utf-8"))
            item = {
                k: row[k]
                for k in (
                    "sample_id",
                    "split",
                    "split_group",
                    "query",
                    "target_id",
                    "pixel_sha256",
                    "answer",
                )
            }
            image_path = Path(row["image"])
            original_hash = row["pixel_sha256"]
            with Image.open(image_path) as image:
                resized = image.convert("RGB").resize(
                    (args.input_side, args.input_side), Image.Resampling.BILINEAR
                )
            encoded = io.BytesIO()
            if args.jpeg_quality is not None:
                resized.save(encoded, format="JPEG", quality=args.jpeg_quality)
                extension = ".jpg"
            else:
                resized.save(encoded, format="PNG")
                extension = ".png"
            transmitted = Image.open(io.BytesIO(encoded.getvalue())).convert("RGB")
            transmitted_hash = hashlib.sha256(np.asarray(transmitted).tobytes()).hexdigest()
            local_image = image_dir / (transmitted_hash + extension)
            if not local_image.exists():
                local_image.write_bytes(encoded.getvalue())
            image_name = "images/" + transmitted_hash + extension
            images[image_name] = local_image
            item.update(pixel_sha256=transmitted_hash, source_pixel_sha256=original_hash)
            mask_name = "masks/" + hashlib.sha256(row["sample_id"].encode()).hexdigest() + ".npz"
            masks[mask_name] = source / label["mask"]
            item.update(image=image_name, mask=mask_name)
            with Image.open(image_path) as image:
                pixels = np.asarray(image.convert("RGB"))
            if hashlib.sha256(pixels.tobytes()).hexdigest() != row["pixel_sha256"]:
                raise ValueError("Image digest mismatch")
            packed[split].append(item)
    plan = dict(
        schema="rua.fastvision.pilot.v1",
        seed=20261203,
        feature_width=128,
        epochs=30,
        learning_rate=0.001,
        optimizer="AdamW",
        image_min_pixels=65536,
        image_max_pixels=589824,
        transmitted_image_side=args.input_side,
        transmitted_jpeg_quality=args.jpeg_quality,
        resize_policy="Bilinear source RGB; labels scored at original normalized coordinates",
        backbone_revision="0f8014190d645392e9da2859f087e7b200849935",
        checkpoint="DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B",
        scope="Frozen 4B visual branch and token embeddings; train independent dense head",
        latency_target_ratio=0.1,
        fixed_final_epoch=True,
        test_used_for_selection=False,
        deployment_ready=False,
        truth_used_for_online_inference=False,
        inputs="RGB and target text only; masks solely offline scoring",
        counts={s: len(v) for s, v in packed.items()},
        unique_rgb=len(images),
        limitations=[
            "Two held-out families, correlated synthetic transforms",
            "Novel object words may not generalize; refusal and localization both scored",
            "Latency of visual branch plus new head is not full 4B language inference",
            "No trained holding/completion classifier or physical control",
        ],
    )
    with tarfile.open(args.out / "payload.tar.gz", "w:gz") as archive:
        for name, value in [
            (s + ".jsonl", "".join(json.dumps(r) + "\n" for r in rows))
            for s, rows in packed.items()
        ] + [("plan.json", json.dumps(plan))]:
            body = value.encode()
            info = tarfile.TarInfo(name)
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
        for name, path in {**images, **masks}.items():
            archive.add(path, arcname=name, recursive=False)
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    payload = args.out / "payload.tar.gz"
    summary = dict(
        bytes=payload.stat().st_size,
        sha256=hashlib.sha256(payload.read_bytes()).hexdigest(),
        counts=plan["counts"],
        unique_rgb=len(images),
    )
    (args.out / "payload.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
