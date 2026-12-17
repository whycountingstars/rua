import argparse
import hashlib
import io
import json
import random
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import load_dataset, pixel_hash, write_json, write_jsonl  # noqa: E402
from predict import build_prompt  # noqa: E402


def supervised_answer(root, sample):
    label = json.loads((root / sample["annotation"]).read_text())
    if label.get("tiny_target_exclude_from_sft"):
        return None
    mask = np.load(root / label["mask"], allow_pickle=False)["mask"].astype(bool)
    answer = {
        key: label[key] for key in ("target_id", "visibility", "bbox_xyxy_norm", "anchor_xy_norm")
    }
    if mask.any():
        distance = distance_transform_edt(mask)
        rows, cols = np.nonzero(distance >= distance.max() - 0.001)
        centre = np.array(np.nonzero(mask)).mean(axis=1)
        index = np.argmin((rows - centre[0]) ** 2 + (cols - centre[1]) ** 2)
        point = [
            round(float(cols[index] / (mask.shape[1] - 1)), 4),
            round(float(rows[index] / (mask.shape[0] - 1)), 4),
        ]
        if not mask[round(point[1] * (mask.shape[0] - 1)), round(point[0] * (mask.shape[1] - 1))]:
            raise ValueError("Quantized teacher point left target mask")
        answer["anchor_xy_norm"] = point
        answer["bbox_xyxy_norm"] = [round(float(v), 4) for v in answer["bbox_xyxy_norm"]]
    return answer


def choose_balanced(rows, count, seed):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["answer"]["visibility"], row["target_id"])].append(row)
    rng = random.Random(seed)
    keys = sorted(groups)
    for values in groups.values():
        rng.shuffle(values)
    selected = []
    while len(selected) < count and any(groups.values()):
        for key in keys:
            if groups[key] and len(selected) < count:
                selected.append(groups[key].pop())
    return selected


def build(root, out, train_count=128, eval_count=16):
    data_root, samples = load_dataset(root / "manifest.jsonl")
    candidates = defaultdict(list)
    excluded = Counter()
    for sample in samples:
        answer = supervised_answer(data_root, sample)
        if answer is None:
            excluded["tiny_target"] += 1
            continue
        image_path = data_root / sample["input"]["image"]
        with Image.open(image_path) as image:
            if pixel_hash(np.asarray(image.convert("RGB"))) != sample["input"]["pixel_sha256"]:
                raise ValueError("Training image no longer matches annotation")
        candidates[sample["split"]].append(
            dict(
                sample_id=sample["sample_id"],
                target_id=sample["input"]["target_id"],
                image=str(image_path.absolute()),
                pixel_sha256=sample["input"]["pixel_sha256"],
                query=sample["input"]["query"],
                prompt=build_prompt(sample["input"]),
                answer=answer,
                split=sample["split"],
                split_group=sample["split_group"],
                variant=sample.get("variant", "original"),
            )
        )
    selected = {}
    for split in ("train", "validation", "test"):
        selected[split] = choose_balanced(
            candidates[split], train_count if split == "train" else eval_count, 20261203
        )
        if len(selected[split]) != (train_count if split == "train" else eval_count):
            raise ValueError(f"Insufficient independent {split} candidates")
    image_splits, groups = {}, {}
    out.mkdir(parents=True, exist_ok=False)
    for split, records in selected.items():
        for row in records:
            if image_splits.setdefault(row["pixel_sha256"], split) != split:
                raise ValueError("Pilot image leaked across split")
            if groups.setdefault(row["split_group"], split) != split:
                raise ValueError("Pilot group leaked across split")
        write_jsonl(out / f"{split}.jsonl", records)
    plan = dict(
        schema="rua.locator.pilot.v1",
        dataset=str(root.absolute()),
        train_examples=len(selected["train"]),
        validation_examples=len(selected["validation"]),
        test_examples=len(selected["test"]),
        seed=20261203,
        optimizer_steps=64,
        gradient_accumulation=2,
        learning_rate=0.0001,
        lora_rank=8,
        lora_alpha=16,
        max_input_tokens=2048,
        max_new_tokens=192,
        image_max_pixels=256 * 256,
        task="four-field RGB target selection only; no temporal or XYZ generation",
        excluded=dict(excluded),
        candidate_counts={s: len(v) for s, v in candidates.items()},
        split_groups={s: sorted({r["split_group"] for r in v}) for s, v in selected.items()},
        visibility_counts={
            s: dict(Counter(r["answer"]["visibility"] for r in v)) for s, v in selected.items()
        },
        limited_pilot_ready=True,
        deployment_ready=False,
        constraints=[
            "no test-driven checkpoint selection; one fixed final checkpoint",
            "synthetic correlated image variants, only engineering pilot",
            "base original GRPO model retained; not a comparison to generic Qwen base",
            "bounded 64 steps; no unbounded search or success claims from loss",
        ],
    )
    write_json(out / "plan.json", plan)
    with tarfile.open(out / "payload.tar.gz", "w:gz") as archive:
        images = {}
        for split, records in selected.items():
            packed = []
            for record in records:
                item = dict(record)
                source = Path(item["image"])
                name = "images/" + item["pixel_sha256"] + ".png"
                images[name] = source
                item["image"] = name
                packed.append(item)
            content = "".join(json.dumps(r) + "\n" for r in packed).encode()
            info = tarfile.TarInfo(split + ".jsonl")
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
        content = json.dumps(plan).encode()
        info = tarfile.TarInfo("plan.json")
        info.size = len(content)
        archive.addfile(info, io.BytesIO(content))
        for name, source in images.items():
            archive.add(source, arcname=name, recursive=False)
    write_json(
        out / "payload.json",
        dict(
            size=(out / "payload.tar.gz").stat().st_size,
            sha256=hashlib.sha256((out / "payload.tar.gz").read_bytes()).hexdigest(),
            unique_images=len(images),
            training_started=False,
        ),
    )
    return plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.dataset, args.out), indent=2))


if __name__ == "__main__":
    main()
