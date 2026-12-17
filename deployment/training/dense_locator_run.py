import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from dense_locator import DenseLocator, decode_dense, dense_targets
from reliability_score import score_frame, summarize
from torch.nn import functional as F
from torch.utils.data import DataLoader, Dataset


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


class Frames(Dataset):
    def __init__(self, data, rows, size=448):
        if any(row["split"] != "train" for row in rows):
            raise ValueError("Dense training loader only accepts train rows")
        self.data, self.rows, self.size = data, rows, size

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        image = cv2.cvtColor(cv2.imread(str(self.data / row["image"])), cv2.COLOR_BGR2RGB)
        instance_map = np.load(self.data / row["mask"], allow_pickle=False)["instance_map"]
        if random.random() < 0.5:
            low = random.choice([192, 256, 320])
            image = cv2.resize(
                cv2.resize(image, (low, low), interpolation=cv2.INTER_AREA),
                (row["width"], row["height"]),
                interpolation=cv2.INTER_LINEAR,
            )
        if random.random() < 0.5:
            image, instance_map = image[:, ::-1], instance_map[:, ::-1]
        h, w = instance_map.shape
        if random.random() < 0.7:
            x = random.randrange(w - self.size + 1)
            y = random.randrange(h - self.size + 1)
            image = image[y : y + self.size, x : x + self.size]
            instance_map = instance_map[y : y + self.size, x : x + self.size]
        else:
            image = cv2.resize(image, (self.size, self.size), interpolation=cv2.INTER_AREA)
            instance_map = cv2.resize(
                instance_map, (self.size, self.size), interpolation=cv2.INTER_NEAREST
            )
        image = np.clip(image.astype(np.float32) * random.uniform(0.85, 1.15), 0, 255) / 255.0
        target, weight = dense_targets(instance_map, row["instances"])
        return (
            torch.from_numpy(image.copy()).permute(2, 0, 1),
            torch.from_numpy(target),
            torch.from_numpy(weight),
        )


@torch.inference_mode()
def validate(model, data, rows, classes, out, name):
    model.eval()
    all_details = {mode: {t: [] for t in [0.3, 0.5, 0.7, 0.85]} for mode in ["native", "low256"]}
    timings = []
    predictions = []
    for index, row in enumerate(rows):
        source = data / row["image"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != row["image_sha256"]:
            raise ValueError("RGB changed")
        image = cv2.cvtColor(cv2.imread(str(source)), cv2.COLOR_BGR2RGB)
        truth = np.load(data / row["mask"], allow_pickle=False)["instance_map"]
        for mode in all_details:
            pixels = (
                image
                if mode == "native"
                else cv2.resize(
                    cv2.resize(image, (256, 256), interpolation=cv2.INTER_AREA),
                    (row["width"], row["height"]),
                    interpolation=cv2.INTER_LINEAR,
                )
            )
            tensor = (
                torch.from_numpy(pixels)
                .permute(2, 0, 1)
                .unsqueeze(0)
                .to("cuda", dtype=torch.float32)
                / 255
            )
            torch.cuda.synchronize()
            start = time.perf_counter()
            logits = model(tensor)[0]
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - start
            for threshold in all_details[mode]:
                detections = decode_dense(logits, classes, threshold)
                details = score_frame(row, truth, detections, threshold)
                for detail in details:
                    detail["primary"] = detail["target"] == row.get("primary_target")
                all_details[mode][threshold].extend(details)
                predictions.append(
                    dict(
                        frame_id=row["frame_id"],
                        image_sha256=row["image_sha256"],
                        mode=mode,
                        threshold=threshold,
                        detections=detections,
                    )
                )
            timings.append(
                dict(
                    frame_id=row["frame_id"],
                    mode=mode,
                    forward_s=elapsed,
                    warm=index >= 3,
                    all_threshold_decode_s=time.perf_counter() - start,
                )
            )
    summaries = []
    for threshold in all_details["native"]:
        entry = dict(threshold=threshold, modes={})
        gate_rates = []
        for mode, values in all_details.items():
            details = values[threshold]
            summary = summarize(details)
            primary = summarize([d for d in details if d["primary"]])
            entry["modes"][mode] = dict(all=summary, primary=primary)
            gate_rates.extend(
                (
                    summary["hit_rate"],
                    primary["hit_rate"],
                    summary["breakdown"]["camera"]["robot0_eye_in_hand"]["hit_rate"],
                )
            )
        entry["selection_key"] = [min(gate_rates), sum(gate_rates), threshold]
        summaries.append(entry)
    write(out / f"{name}_summary.json", summaries)
    write(out / f"{name}_timings.json", timings)
    with (out / f"{name}_predictions.jsonl").open("w") as handle:
        for row in predictions:
            handle.write(json.dumps(row) + "\n")
    return max(summaries, key=lambda e: e["selection_key"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--pretrained", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=20)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(4)
    torch.manual_seed(20261204)
    np.random.seed(20261204)
    random.seed(20261204)
    rows = [json.loads(s) for s in (args.data / "manifest.jsonl").read_text().splitlines()]
    classes = json.loads((args.data / "plan.json").read_text())["classes"]
    train = [r for r in rows if r["split"] == "train"]
    val = [r for r in rows if r["split"] == "validation"]
    plan = dict(
        epochs=args.epochs,
        classes=classes,
        train_frames=len(train),
        validation_frames=len(val),
        backbone="LRASPP MobileNetV3-large pretrained COCO, full-resolution RGB refinement",
        pretrained_sha256=hashlib.sha256(args.pretrained.read_bytes()).hexdigest(),
        manifest_sha256=hashlib.sha256((args.data / "manifest.jsonl").read_bytes()).hexdigest(),
        split="Train only original train; task8 development selection; no old/new test calls",
        seed=20261204,
        crop=448,
        batch=6,
        lr=0.0003,
        threshold_grid=[0.3, 0.5, 0.7, 0.85],
        selection=(
            "Every4 epochs max min(native/low256 all, primary, wrist); then sum, then threshold"
        ),
        dense_decoding=(
            "One highest-confidence connected component per class; "
            "repeated-class identity not solved"
        ),
        checkpoint_selection_no_test=True,
        actionable=False,
    )
    write(args.out / "plan.json", plan)
    model = DenseLocator(len(classes), args.pretrained).cuda()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003, weight_decay=0.0001)
    loader = DataLoader(
        Frames(args.data, train),
        batch_size=6,
        shuffle=True,
        num_workers=4,
        pin_memory=True,
        drop_last=False,
    )
    best = None
    for epoch in range(1, args.epochs + 1):
        model.train()
        start = time.perf_counter()
        losses = []
        for rgb, target, weight in loader:
            rgb, target, weight = (
                rgb.cuda(non_blocking=True),
                target.cuda(non_blocking=True),
                weight.cuda(non_blocking=True),
            )
            optimizer.zero_grad(set_to_none=True)
            logits = model(rgb)
            raw_loss = F.cross_entropy(logits, target, reduction="none")
            loss = (raw_loss * weight).sum() / weight.sum()
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5)
            optimizer.step()
            losses.append(float(loss.detach()))
        event = dict(epoch=epoch, loss=float(np.mean(losses)), train_s=time.perf_counter() - start)
        print(json.dumps(event), flush=True)
        with (args.out / "training.jsonl").open("a") as handle:
            handle.write(json.dumps(event) + "\n")
        if epoch % 4 == 0 or epoch == args.epochs:
            selection = validate(
                model, args.data, val, classes, args.out, f"validation_epoch{epoch}"
            )
            print(json.dumps(dict(epoch=epoch, validation=selection)), flush=True)
            if best is None or selection["selection_key"] > best["selection_key"]:
                best = dict(epoch=epoch, **selection)
                torch.save(
                    dict(model=model.state_dict(), classes=classes), args.out / "selected.pt"
                )
                write(args.out / "selection.json", best)
    write(
        args.out / "result.json",
        dict(
            validation=best,
            test_evaluated=False,
            actionable=False,
            selected_sha256=hashlib.sha256((args.out / "selected.pt").read_bytes()).hexdigest(),
            peak_cuda_bytes=torch.cuda.max_memory_allocated(),
            pid=os.getpid(),
        ),
    )


if __name__ == "__main__":
    main()
