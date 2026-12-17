import argparse
import json
from pathlib import Path

import numpy as np
from dataset import load_dataset, pixel_hash, write_json, write_jsonl
from PIL import Image
from predict import build_prompt


def export_records(root, samples, split):
    records = []
    for sample in samples:
        if sample["split"] != split:
            continue
        data = sample["input"]
        label = json.loads((root / sample["annotation"]).read_text(encoding="utf-8"))
        image_path = (root / data["image"]).resolve()
        if not image_path.is_relative_to((root / "inputs").resolve()):
            raise ValueError("SFT input image must be under inputs/")
        with Image.open(image_path) as image:
            digest = pixel_hash(np.asarray(image.convert("RGB")))
        if not digest == data["pixel_sha256"] == label["pixel_sha256"]:
            raise ValueError("Image/label hash mismatch")
        if data["target_id"] != label["target_id"]:
            raise ValueError("SFT target identity mismatch")
        answer = {
            k: label[k] for k in ("target_id", "visibility", "bbox_xyxy_norm", "anchor_xy_norm")
        }
        records.append(
            dict(
                schema="rua.perception.sft.v1",
                sample_id=sample["sample_id"],
                split_group=sample["split_group"],
                split=split,
                messages=[
                    dict(
                        role="user",
                        content=[
                            dict(type="image", image=str(image_path)),
                            dict(type="text", text=build_prompt(data)),
                        ],
                    ),
                    dict(
                        role="assistant",
                        content=[
                            dict(
                                type="text",
                                text=json.dumps(answer, ensure_ascii=False, separators=(",", ":")),
                            )
                        ],
                    ),
                ],
            )
        )
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--split", choices=["train", "validation", "test"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, samples = load_dataset(args.manifest)
    records = export_records(root, samples, args.split)
    if not records:
        parser.error(f"No {args.split} samples; collect additional task families")
    args.out.mkdir(parents=True, exist_ok=False)
    write_jsonl(args.out / f"{args.split}.jsonl", records)
    write_json(
        args.out / "result.json",
        dict(
            split=args.split,
            records=len(records),
            groups=len({r["split_group"] for r in records}),
            training_started=False,
            scope="Portable messages; adapt image paths and processor for the chosen trainer",
            temporal_states_exported=False,
            supervision="visible-instance mask selections and absence",
        ),
    )
    print(json.dumps(dict(split=args.split, records=len(records), training_started=False)))


if __name__ == "__main__":
    main()
