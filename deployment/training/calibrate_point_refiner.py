import argparse
import hashlib
import json
from pathlib import Path

import torch
from part_point_refiner import ROOT, PointRefiner, base, correctness_targets


def wilson_lower(hits, n):
    if not n:
        return 0
    z = 1.959963984540054
    p = hits / n
    return (p + z * z / (2 * n) - z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (
        1 + z * z / n
    )


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--predicted-data", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    torch.set_num_threads(3)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    model = PointRefiner().cuda().eval()
    model.load_state_dict(checkpoint["model"])
    if args.predicted_data:
        import numpy as np

        data = np.load(args.predicted_data / "selection.npz")
        rgb = torch.from_numpy(data["rgb"]).cuda().permute(0, 3, 1, 2)
        masks = torch.from_numpy(data["masks"]).cuda()
        cats = torch.from_numpy(data["categories"]).cuda()
        present = torch.from_numpy(data["present"]).cuda().float()
    else:
        groups, _ = base.load_data(ROOT / "runs/B_part_expanded_20261209_v1/manifest.json")
        rgb, masks, cats, present = base.tensors(groups[True], "cuda:0")
    confidence, correct = [], []
    for indices in torch.arange(len(cats), device="cuda").split(64):
        logits, trust = model(rgb[indices].float() / 255, cats[indices])
        confidence.extend(trust.sigmoid().cpu().tolist())
        correct.extend(
            correctness_targets(logits, masks[indices].float() / 255, present[indices])
            .cpu()
            .tolist()
        )
    parents = [1.0] * len(confidence)
    parent_thresholds = (0.1,)
    if args.predicted_data:
        records = [
            json.loads(line)
            for line in (args.predicted_data / "samples.jsonl").read_bytes().splitlines()
        ]
        parents = [
            row["parent_confidence"] for row in records if base.internal_val(row["image_id"])
        ]
        assert len(parents) == len(confidence)
        parent_thresholds = (0.1, 0.25, 0.5, 0.75)
    rows = []
    for parent_threshold in parent_thresholds:
        for threshold in (0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.97, 0.99, 0.995, 0.999):
            accepted = [
                ok
                for score, ok, parent_conf in zip(confidence, correct, parents, strict=True)
                if score >= threshold and parent_conf >= parent_threshold
            ]
            hits = int(sum(accepted))
            rows.append(
                dict(
                    threshold=threshold,
                    parent_threshold=parent_threshold,
                    accepted=len(accepted),
                    correct=hits,
                    precision=hits / len(accepted) if accepted else None,
                    wilson95_lower=wilson_lower(hits, len(accepted)),
                    positive_coverage=hits / int(present.sum()),
                )
            )
    eligible = [row for row in rows if row["accepted"] >= 30 and row["wilson95_lower"] >= 0.9]
    result = dict(
        split=(
            "same internal selection used for checkpoint; exploratory calibration, "
            "not independent risk guarantee"
        ),
        frozen_thresholds=rows,
        selected=max(eligible, key=lambda row: (row["correct"], -row["threshold"]))
        if eligible
        else None,
        rule=(
            "choose highest correct coverage among fixed quality/parent threshold grid, "
            ">=30 accepted and Wilson95 lower >=0.9; else no trusted path. "
            "Same selection set reused, no independent or multiple-comparison risk guarantee."
        ),
        test_used_for_threshold_selection=False,
        predicted_crop_data=str(args.predicted_data) if args.predicted_data else None,
        checkpoint_sha256=hashlib.sha256(args.checkpoint.read_bytes()).hexdigest(),
    )
    (args.out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
