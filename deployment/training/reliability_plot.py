import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    result = json.loads((args.result / "result.json").read_text())
    summary = result["test"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    names = ["Overall"] + list(summary["breakdown"]["camera"])
    values = [summary["hit_rate"]] + [
        v["hit_rate"] for v in summary["breakdown"]["camera"].values()
    ]
    axes[0].bar(
        range(len(names)), np.asarray(values) * 100, color=["#2456a6", "#267a69", "#8b6036"]
    )
    axes[0].set_xticks(range(len(names)), names, rotation=20, ha="right")
    axes[0].axhline(90, color="red", ls="--", lw=1)
    axes[0].set_ylim(0, 105)
    axes[0].set_ylabel("Strict visible-target point hit rate (%)")
    for index, value in enumerate(values):
        axes[0].text(index, value * 100 + 1, f"{value:.1%}", ha="center")
    categories = list(summary["breakdown"]["category"])
    rates = [summary["breakdown"]["category"][k]["hit_rate"] * 100 for k in categories]
    axes[1].barh(range(len(categories)), rates, color="#2456a6")
    axes[1].set_yticks(
        range(len(categories)),
        [
            k.replace("glazed_rim_porcelain_ramekin", "ramekin")
            .replace("akita_black_bowl", "black bowl")
            .replace("_", " ")
            for k in categories
        ],
    )
    axes[1].axvline(90, color="red", ls="--", lw=1)
    axes[1].set_xlim(0, 105)
    axes[1].set_xlabel("Strict point hits (%)")
    timings = json.loads((args.result / "test_timings.json").read_text())
    warm = [r["total_with_anchor_s"] * 1000 for r in timings if r["warm"]]
    axes[2].hist(warm, bins=18, color="#267a69", alpha=0.85)
    axes[2].axvline(np.median(warm), color="black", ls="--", label=f"p50 {np.median(warm):.1f} ms")
    axes[2].axvline(
        np.quantile(warm, 0.95), color="red", ls="--", label=f"p95 {np.quantile(warm, 0.95):.1f} ms"
    )
    axes[2].set_xlabel("Node-local RGB -> detection and anchor (ms)")
    axes[2].set_ylabel("Frames")
    axes[2].legend(fontsize=8)
    fig.suptitle(
        f"YOLO11s-seg: {summary['hits']}/{summary['visible_queries']} strict test hits; "
        "no robot actions"
    )
    fig.tight_layout()
    fig.savefig(args.out / "quality_latency.png", dpi=180)
    plt.close(fig)
    latency = dict(
        warm_frames=len(warm),
        p50_ms=float(np.median(warm)),
        p95_ms=float(np.quantile(warm, 0.95)),
        scope=(
            "Node-local only; excludes network, planner, VLA and actions; "
            "test fixed after validation"
        ),
    )
    (args.out / "latency.json").write_text(json.dumps(latency, indent=2))
    csv_path = args.result / "source_training_results.csv"
    if csv_path.exists():
        records = list(csv.DictReader(csv_path.open()))
        fig, axes = plt.subplots(1, 2, figsize=(10, 3.5))
        epochs = [int(r["epoch"]) for r in records]
        for field in ["train/box_loss", "train/seg_loss", "train/cls_loss"]:
            axes[0].plot(epochs, [float(r[field]) for r in records], label=field)
        axes[0].legend()
        axes[0].set_xlabel("Epoch")
        axes[0].set_ylabel("Training loss")
        for field in ["metrics/mAP50-95(B)", "metrics/mAP50-95(M)"]:
            axes[1].plot(epochs, [float(r[field]) for r in records], label=field)
        axes[1].legend()
        axes[1].set_xlabel("Epoch")
        axes[1].set_ylabel("Validation detector metrics")
        fig.tight_layout()
        fig.savefig(args.out / "training.png", dpi=180)
        plt.close(fig)
    print(json.dumps(latency))


if __name__ == "__main__":
    main()
