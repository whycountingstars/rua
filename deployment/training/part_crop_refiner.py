import argparse
import hashlib
import json
import math
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F
from torchvision.models import resnet18

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT))
from deployment.local_rua.evaluation.part_metrics import decode_mask  # noqa: E402

CLASSES = ("laptop_computer:screen", "mug:handle", "bottle:cap")
SIZE = 112


def expanded_box(box, shape):
    h, w = shape[:2]
    x, y, r, b = box
    dx, dy = 0.15 * (r - x), 0.15 * (b - y)
    return (
        max(0, math.floor(x - dx)),
        max(0, math.floor(y - dy)),
        min(w, math.ceil(r + dx)),
        min(h, math.ceil(b + dy)),
    )


def internal_val(image_id):
    return int(hashlib.sha256(str(image_id).encode()).hexdigest()[:8], 16) % 10 == 0


def load_data(manifest_path):
    groups = {False: [], True: []}
    skipped = []
    pos_images = {False: set(), True: set()}
    for row in json.loads(manifest_path.read_bytes())["images"]:
        image_id = row["image_id"]
        img = np.asarray(Image.open(manifest_path.parent / row["file"]).convert("RGB"))
        shape = img.shape[:2]
        group = internal_val(image_id)
        pos_images[group].add(image_id)
        for part in row["parts"]:
            x, y, r, b = part["parent_crop_xyxy"]
            mask = decode_mask(part["annotation"]["segmentation"], shape)[y:b, x:r]
            parent = decode_mask(part["parent"]["segmentation"], shape)[y:b, x:r]
            mask = mask & parent
            if not np.any(mask):
                skipped.append(part["annotation"]["id"])
                continue
            rgb = cv2.resize(img[y:b, x:r], (SIZE, SIZE))
            m = cv2.resize(mask.astype("float32"), (SIZE, SIZE), interpolation=cv2.INTER_AREA)
            groups[group].append(
                (rgb, (m * 255).round().astype("uint8"), CLASSES.index(part["category"]), 1)
            )
        rng = random.Random(image_id)
        h, w = shape
        for cat in row["explicit_negative"]:
            side = rng.randint(max(1, min(h, w) // 5), min(h, w))
            x, y = rng.randrange(w - side + 1), rng.randrange(h - side + 1)
            rgb = cv2.resize(img[y : y + side, x : x + side], (SIZE, SIZE))
            groups[group].append((rgb, np.zeros((SIZE, SIZE), np.uint8), CLASSES.index(cat), 0))
    return groups, {
        "skipped_ids": skipped,
        "train_images": len(pos_images[False]),
        "selection_images": len(pos_images[True]),
    }


class Refiner(nn.Module):
    def __init__(self, backbone=None):
        super().__init__()
        net = resnet18()
        if backbone:
            net.load_state_dict(torch.load(backbone, weights_only=True, map_location="cpu"))
        self.stem = nn.Sequential(net.conv1, net.bn1, net.relu)
        self.low = nn.Sequential(net.maxpool, net.layer1)
        self.mid = net.layer2
        self.high = net.layer3
        self.projects = nn.ModuleList(nn.Conv2d(c, 32, 1) for c in (64, 64, 128, 256))
        self.head = nn.Sequential(
            nn.Conv2d(128, 64, 3, padding=1), nn.BatchNorm2d(64), nn.ReLU(), nn.Conv2d(64, 3, 1)
        )
        self.present = nn.Linear(256, 3)
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

    def forward(self, rgb, cats):
        a = self.stem((rgb - self.mean) / self.std)
        b = self.low(a)
        c = self.mid(b)
        d = self.high(c)
        feats = [
            F.interpolate(proj(f), size=a.shape[-2:], mode="bilinear", align_corners=False)
            for proj, f in zip(self.projects, (a, b, c, d), strict=True)
        ]
        idx = torch.arange(len(cats), device=cats.device)
        masks = self.head(torch.cat(feats, dim=1))[idx, cats]
        masks = F.interpolate(
            masks[:, None], size=rgb.shape[-2:], mode="bilinear", align_corners=False
        )[:, 0]
        return masks, self.present(d.mean((2, 3)))[idx, cats]


def tensors(rows, device):
    rgb, masks, cats, present = zip(*rows, strict=True)
    return (
        torch.from_numpy(np.stack(rgb)).to(device).permute(0, 3, 1, 2),
        torch.from_numpy(np.stack(masks)).to(device),
        torch.tensor(cats, device=device),
        torch.tensor(present, device=device, dtype=torch.float),
    )


def augment(rgb, masks):
    n = len(rgb)
    device = rgb.device
    scales = torch.rand(n, 2, device=device) * 0.34 + 0.84
    scales[:, 0] *= torch.where(torch.rand(n, device=device) > 0.5, 1, -1)
    theta = torch.zeros(n, 2, 3, device=device)
    theta[:, 0, 0], theta[:, 1, 1] = scales[:, 0], scales[:, 1]
    theta[:, :, 2] = torch.rand(n, 2, device=device) * 0.26 - 0.13
    grid = F.affine_grid(theta, rgb.shape, align_corners=False)
    rgb = F.grid_sample(rgb, grid, padding_mode="border", align_corners=False)
    rgb = (rgb * (torch.rand(n, 3, 1, 1, device=device) * 0.36 + 0.82)).clamp(0, 1)
    masks = F.grid_sample(masks[:, None], grid, align_corners=False)[:, 0]
    return rgb, masks


@torch.inference_mode()
def validate(net, ts):
    rgb, masks, cats, present = ts
    net.eval()
    hits = torch.zeros_like(present, dtype=torch.bool)
    conf = torch.zeros_like(present)
    for idx in torch.arange(len(cats), device=cats.device).split(64):
        logits, exist = net(rgb[idx].float() / 255.0, cats[idx])
        pos = logits.flatten(1).argmax(1)
        hits[idx] = masks[idx].flatten(1).gather(1, pos[:, None])[:, 0] >= 128
        conf[idx] = exist.sigmoid()
    reports = []
    for threshold in (0.1, 0.25, 0.5, 0.75, 0.9):
        yes = present.bool()
        accept = conf >= threshold
        by_cat = [
            (int((hits & yes & accept & (cats == i)).sum()), int((yes & (cats == i)).sum()))
            for i in range(3)
        ]
        fpr = float(accept[~yes].float().mean())
        score = sum(k / n for k, n in by_cat) / 3 - 0.15 * fpr
        reports.append(
            dict(
                threshold=threshold,
                by_category=by_cat,
                negative_alarms=int(accept[~yes].sum()),
                negatives=int((~yes).sum()),
                score=score,
            )
        )
    return max(reports, key=lambda row: row["score"])


def train(args):
    torch.manual_seed(20261209)
    torch.cuda.manual_seed_all(20261209)
    torch.set_num_threads(3)
    cv2.setNumThreads(1)
    device = torch.device(args.device)
    begin = time.perf_counter()
    groups, metadata = load_data(args.manifest)
    a, b = [tensors(groups[g], device) for g in (False, True)]
    metadata.update(
        classes=CLASSES,
        train_sample_count=len(groups[False]),
        selection_sample_count=len(groups[True]),
        device=torch.cuda.get_device_name(device),
        seed=20261209,
        epochs=args.epochs,
    )
    del groups
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "data.json").write_text(json.dumps(metadata, indent=2))
    print(
        "prepared", metadata["train_sample_count"], metadata["selection_sample_count"], flush=True
    )
    net = Refiner(args.backbone).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=0.00055)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs, eta_min=0.00004)
    best = -1.0
    scaler = torch.amp.GradScaler("cuda")
    for epoch in range(1, args.epochs + 1):
        net.train()
        for idx in torch.randperm(len(a[0]), device=device).split(args.batch):
            rgb, masks = augment(a[0][idx].float() / 255.0, a[1][idx].float() / 255.0)
            present = a[3][idx]
            with torch.autocast(device_type="cuda", dtype=torch.float16):
                logits, exist = net(rgb, a[2][idx])
            logits, exist = logits.float(), exist.float()
            prob = logits.sigmoid()
            denom = prob.sum((1, 2)) + masks.sum((1, 2))
            dice = 1 - (2 * (prob * masks).sum((1, 2)) + 1) / (denom + 1)
            loss = (
                F.binary_cross_entropy_with_logits(logits, masks, weight=1 + 3 * masks)
                + dice.mean()
            )
            loss = loss + 0.25 * F.binary_cross_entropy_with_logits(
                exist, present, weight=1 + 12 * (1 - present)
            )
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
        scheduler.step()
        metrics = validate(net, b)
        metrics.update(epoch=epoch, elapsed_s=time.perf_counter() - begin)
        with (args.out / "epochs.jsonl").open("a") as out:
            out.write(json.dumps(metrics) + "\n")
        if metrics["score"] > best:
            best = metrics["score"]
            torch.save(
                {"model": net.state_dict(), "metrics": metrics, "classes": CLASSES},
                args.out / "best.tmp",
            )
            (args.out / "best.tmp").replace(args.out / "best.pt")
        print(json.dumps(metrics), flush=True)


@torch.inference_mode()
def predict_crops(model, image, parents, threshold):
    device = next(model.parameters()).device
    crops, boxes, kept = [], [], []
    for p in parents:
        box = expanded_box(p["parent_bbox_xyxy"], image.shape)
        x, y, r, b = box
        if r <= x or b <= y:
            continue
        boxes.append(box)
        kept.append(p)
        crops.append(cv2.resize(image[y:b, x:r], (SIZE, SIZE)))
    if not crops:
        return []
    rgb = torch.from_numpy(np.stack(crops)).to(device).permute(0, 3, 1, 2).float() / 255
    cats = torch.tensor([CLASSES.index(p["category"]) for p in kept], device=device)
    masks, present = model(rgb, cats)
    rows = []
    for p, box, prob, conf in zip(
        kept, boxes, masks.sigmoid().cpu().numpy(), present.sigmoid().cpu().tolist(), strict=True
    ):
        if conf < threshold:
            continue
        x, y, r, b = box
        prob = cv2.resize(prob, (r - x, b - y))
        iy, ix = np.unravel_index(prob.argmax(), prob.shape)
        binary = (prob >= min(0.5, prob[iy, ix] * 0.70)).astype("uint8")
        _, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
        bx, by, bw, bh, _ = stats[labels[iy, ix]]
        rows.append(
            dict(
                category=p["category"],
                point_xy=[int(ix) + x, int(iy) + y],
                bbox_xyxy=[x + int(bx), y + int(by), x + int(bx + bw), y + int(by + bh)],
                parent_bbox_xyxy=p["parent_bbox_xyxy"],
                parent_confidence=p["parent_confidence"],
                parent_association=True,
                confidence=conf,
            )
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--backbone", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--epochs", type=int, default=16)
    parser.add_argument("--batch", type=int, default=64)
    train(parser.parse_args())
