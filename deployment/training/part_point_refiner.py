import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
ROOT = Path(__file__).absolute().parents[2]
DEPS = ROOT / "runs/A_official_parts_20261209_v1/local"
sys.path[:0] = [str(DEPS / "deps312"), str(DEPS / "deps"), str(ROOT)]

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from torch import nn  # noqa: E402
from torch.nn import functional as F  # noqa: E402

BASE_SOURCE = ROOT / "runs/A_part_crop_highres_20261209_v1/base_source.py"
spec = importlib.util.spec_from_file_location("point_refiner_base", BASE_SOURCE)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
base.SIZE = 256


def point_mass_loss(logits, masks, present):
    flat = logits.float().flatten(1)
    region = masks.flatten(1) >= 0.5
    valid = present.bool() & region.any(1)
    if not valid.any():
        return flat.sum() * 0
    values = flat[valid]
    foreground = values.masked_fill(~region[valid], -torch.inf)
    return (values.logsumexp(1) - foreground.logsumexp(1)).mean()


def correctness_targets(logits, masks, present):
    index = logits.detach().flatten(1).argmax(1)
    inside = masks.flatten(1).gather(1, index[:, None])[:, 0] >= 0.5
    return (inside & present.bool()).float()


class PointRefiner(base.Refiner):
    def __init__(self):
        super().__init__()
        self.quality = nn.Sequential(nn.Linear(259, 64), nn.ReLU(), nn.Linear(64, 3))

    def forward_heads(self, rgb, cats):
        a = self.stem((rgb - self.mean) / self.std)
        b = self.low(a)
        c = self.mid(b)
        d = self.high(c)
        features = [
            F.interpolate(layer(value), a.shape[-2:], mode="bilinear", align_corners=False)
            for layer, value in zip(self.projects, (a, b, c, d), strict=True)
        ]
        index = torch.arange(len(cats), device=cats.device)
        masks = self.head(torch.cat(features, dim=1))[index, cats]
        masks = F.interpolate(masks[:, None], rgb.shape[-2:], mode="bilinear", align_corners=False)
        masks = masks[:, 0]
        pooled = d.mean((2, 3))
        exist = self.present(pooled)[index, cats]
        flat = masks.detach().float().flatten(1)
        probabilities = flat.softmax(1)
        entropy = -(probabilities * probabilities.clamp_min(1e-12).log()).sum(1)
        stats = torch.stack(
            (flat.amax(1).sigmoid(), (flat > 0).float().mean(1), entropy / np.log(flat.shape[1])),
            dim=1,
        )
        quality = self.quality(torch.cat((pooled.float(), stats), dim=1))[index, cats]
        return masks, exist, quality

    def forward(self, rgb, cats):
        masks, exist, quality = self.forward_heads(rgb, cats)
        return masks, torch.minimum(exist, quality)


def add_hard_negatives(groups, path, manifest):
    if path is None:
        return {"samples": 0}
    images = {row["image_id"]: row for row in json.loads(manifest.read_bytes())["images"]}
    data = json.loads(path.read_bytes())
    rows = data["rows"]
    counts = {False: 0, True: 0}
    for row in rows:
        original = images[row["image_id"]]
        rgb = np.asarray(Image.open(manifest.parent / original["file"]).convert("RGB"))
        if hashlib.sha256(rgb.tobytes()).hexdigest() != original["pixel_sha256"]:
            raise ValueError("Training image decoder does not match frozen pixel digest")
        box = base.expanded_box(row["parent_bbox_xyxy"], rgb.shape)
        x, y, r, b = box
        if r <= x or b <= y:
            raise ValueError("Invalid hard negative parent box")
        group = base.internal_val(row["image_id"])
        groups[group].append(
            (
                cv2.resize(rgb[y:b, x:r], (256, 256)),
                np.zeros((256, 256), np.uint8),
                base.CLASSES.index(row["category"]),
                0,
            )
        )
        counts[group] += 1
    return {"samples": len(rows), "train": counts[False], "selection": counts[True]}


@torch.inference_mode()
def validate(model, ts):
    rgb, masks, cats, present = ts
    model.eval()
    hits = torch.zeros_like(present, dtype=torch.bool)
    confidence = torch.zeros_like(present)
    for indices in torch.arange(len(cats), device=cats.device).split(64):
        logits, trust = model(rgb[indices].float() / 255, cats[indices])
        hits[indices] = correctness_targets(
            logits, masks[indices].float() / 255, present[indices]
        ).bool()
        confidence[indices] = trust.sigmoid()
    reports = []
    for threshold in (0.1, 0.25, 0.5, 0.75, 0.9):
        accepted = confidence >= threshold
        yes = present.bool()
        by_category = [
            (int((hits & accepted & (cats == c)).sum()), int((yes & (cats == c)).sum()))
            for c in range(3)
        ]
        negative_rate = float(accepted[~yes].float().mean())
        score = sum(k / n for k, n in by_category) / 3 - 0.15 * negative_rate
        accepted_correct = int((hits & accepted).sum())
        reports.append(
            dict(
                threshold=threshold,
                by_category=by_category,
                accepted=int(accepted.sum()),
                accepted_correct=accepted_correct,
                accepted_precision=accepted_correct / max(1, int(accepted.sum())),
                negative_alarms=int(accepted[~yes].sum()),
                negatives=int((~yes).sum()),
                score=score,
            )
        )
    return max(reports, key=lambda report: report["score"])


def train(args):
    torch.manual_seed(20261210)
    torch.cuda.manual_seed_all(20261210)
    torch.set_num_threads(3)
    cv2.setNumThreads(1)
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = ROOT / "runs/B_part_expanded_20261209_v1/manifest.json"
    warm = args.warm_checkpoint or ROOT / "runs/A_part_crop_highres_20261209_v1/best.pt"
    plan = {
        "crop_size": 256,
        "epochs": args.epochs,
        "batch_size": 32,
        "learning_rate": 0.00015,
        "negative_presence_weight": args.negative_weight,
        "seed": 20261210,
        "selection": "fixed image SHA split; macro point hit minus 0.15 negative alarm rate",
        "weights": {
            "segmentation_bce": 1,
            "dice": 1,
            "point_mass": 0.5,
            "exist": 0.25,
            "quality": 0.5,
        },
        "class_sampling": "inverse training sample count; replacement; same epoch sample count",
        "synthetic_occlusion": False,
        "benchmark_used_for_selection": False,
        "warm_checkpoint_sha256": hashlib.sha256(warm.read_bytes()).hexdigest(),
        "base_source_sha256": hashlib.sha256(BASE_SOURCE.read_bytes()).hexdigest(),
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "hard_negatives_sha256": hashlib.sha256(args.hard_negatives.read_bytes()).hexdigest()
        if args.hard_negatives
        else None,
        "predicted_crop_data": str(args.predicted_data) if args.predicted_data else None,
    }
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    (args.out / "source.py").write_bytes(Path(__file__).read_bytes())
    (args.out / "base_source.py").write_bytes(BASE_SOURCE.read_bytes())
    started = time.perf_counter()
    if args.predicted_data:
        tensors = []
        for split in ("train", "selection"):
            data = np.load(args.predicted_data / f"{split}.npz")
            tensors.append(
                (
                    torch.from_numpy(data["rgb"]).cuda().permute(0, 3, 1, 2),
                    torch.from_numpy(data["masks"]).cuda(),
                    torch.from_numpy(data["categories"]).cuda(),
                    torch.from_numpy(data["present"]).cuda().float(),
                )
            )
        a, b = tensors
        metadata = json.loads((args.predicted_data / "summary.json").read_bytes())
    else:
        groups, metadata = base.load_data(manifest)
        metadata["hard_negatives"] = add_hard_negatives(groups, args.hard_negatives, manifest)
        a, b = [base.tensors(groups[group], "cuda:0") for group in (False, True)]
        metadata.update(train_samples=len(groups[False]), selection_samples=len(groups[True]))
        del groups
    (args.out / "data.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    model = PointRefiner().cuda()
    loaded = model.load_state_dict(
        torch.load(warm, map_location="cpu", weights_only=True)["model"], strict=False
    )
    assert loaded.unexpected_keys == [] and all(
        key.startswith("quality.") for key in loaded.missing_keys
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.00015)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.epochs, eta_min=0.000015)
    scaler = torch.amp.GradScaler("cuda")
    counts = torch.bincount(a[2], minlength=3)
    weights = 1 / counts[a[2]].float()
    best = -float("inf")
    for epoch in range(1, args.epochs + 1):
        model.train()
        order = torch.multinomial(weights, len(weights), replacement=True)
        for indices in order.split(32):
            rgb, masks = base.augment(a[0][indices].float() / 255, a[1][indices].float() / 255)
            present = a[3][indices]
            with torch.autocast(device_type="cuda", dtype=torch.float16):
                logits, exist, quality = model.forward_heads(rgb, a[2][indices])
            logits, exist, quality = logits.float(), exist.float(), quality.float()
            probabilities = logits.sigmoid()
            dice = 1 - (2 * (probabilities * masks).sum((1, 2)) + 1) / (
                probabilities.sum((1, 2)) + masks.sum((1, 2)) + 1
            )
            loss = (
                F.binary_cross_entropy_with_logits(logits, masks, weight=1 + 3 * masks)
                + dice.mean()
            )
            loss += 0.5 * point_mass_loss(logits, masks, present)
            loss += 0.25 * F.binary_cross_entropy_with_logits(
                exist, present, weight=1 + (args.negative_weight - 1) * (1 - present)
            )
            loss += 0.5 * F.binary_cross_entropy_with_logits(
                quality, correctness_targets(logits, masks, present)
            )
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite training loss")
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
        scheduler.step()
        metrics = validate(model, b)
        metrics.update(epoch=epoch, elapsed_s=time.perf_counter() - started)
        with (args.out / "epochs.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(metrics) + "\n")
        if metrics["score"] > best:
            best = metrics["score"]
            torch.save(
                {"model": model.state_dict(), "metrics": metrics, "classes": base.CLASSES},
                args.out / "best.tmp",
            )
            (args.out / "best.tmp").replace(args.out / "best.pt")
        print(json.dumps(metrics), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=24)
    parser.add_argument("--hard-negatives", type=Path)
    parser.add_argument("--predicted-data", type=Path)
    parser.add_argument("--warm-checkpoint", type=Path)
    parser.add_argument("--negative-weight", type=float, default=13.0)
    train(parser.parse_args())
