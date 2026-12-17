import argparse
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image, ImageDraw

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    training = read_jsonl(args.results / "training.jsonl")
    summary = json.loads((args.evaluation / "summary.json").read_text())
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    x = np.arange(1, len(training) + 1)
    values = np.array([r["loss"] for r in training])
    axes[0].plot(x, values, color="#b0b6bf", alpha=0.7, label="Per-batch loss")
    axes[0].plot(
        x[7:],
        np.convolve(values, np.ones(8) / 8, mode="valid"),
        color="#245b9e",
        label="8-step mean",
    )
    axes[0].set(
        xlabel="Optimizer step",
        ylabel="Teacher-forced loss",
        title="Training loss: batch class mix varies",
    )
    axes[0].legend(fontsize=8)
    counts = {}
    for stage in ("before", "after"):
        details = []
        for split in ("validation", "test"):
            details.extend(
                json.loads((args.evaluation / f"{split}_{stage}.json").read_text())["details"]
            )
        visible = [row for row in details if row["truth_visible"]]
        counts[stage] = dict(
            total=len(details),
            visible=len(visible),
            format=sum(r["format_valid"] for r in details) / len(details),
            hit=sum(r["anchor_on_target"] for r in visible) / len(visible),
        )
    labels = [
        f"Strict format\n({counts['before']['total']} queries)",
        f"Visible point hit\n({counts['before']['visible']} queries)",
    ]
    before = [counts["before"]["format"], counts["before"]["hit"]]
    after = [counts["after"]["format"], counts["after"]["hit"]]
    for offset, series, color, name in (
        (-0.18, before, "#8e99a5", "Before"),
        (0.18, after, "#bd5b44", "After"),
    ):
        bars = axes[1].bar(np.arange(2) + offset, series, 0.34, color=color, label=name)
        for bar, value in zip(bars, series, strict=True):
            axes[1].text(
                bar.get_x() + bar.get_width() / 2,
                value + 0.025,
                f"{value:.1%}",
                ha="center",
                fontsize=9,
            )
    axes[1].set(
        xticks=np.arange(2),
        xticklabels=labels,
        ylim=(0, 1.16),
        ylabel="Rate",
        title="Format learned; localization failed",
    )
    axes[1].legend(fontsize=8)
    unknown = summary["predicted_visibility"]["after"].get("unknown", 0)
    fig.suptitle(
        f"64-step pilot: {unknown}/{counts['after']['total']} outputs became unknown; "
        "not deployable",
        fontsize=12,
    )
    fig.savefig(args.evaluation / "pilot_review.png", dpi=180)
    plt.close(fig)
    dataset = Path(json.loads((args.plan / "plan.json").read_text())["dataset"])
    samples = {s["sample_id"]: s for s in read_jsonl(dataset / "manifest.jsonl")}
    selected = read_jsonl(args.plan / "test.jsonl")
    after_rows = {r["sample_id"]: r for r in read_jsonl(args.results / "predictions_after.jsonl")}
    details = {
        d["sample_id"]: d
        for d in json.loads((args.evaluation / "test_after.json").read_text())["details"]
    }
    sheet = Image.new("RGB", (4 * 300, 4 * 350), "white")
    draw = ImageDraw.Draw(sheet)
    for i, row in enumerate(selected):
        sample = samples[row["sample_id"]]
        label = json.loads((dataset / sample["annotation"]).read_text())
        tile = Image.open(dataset / sample["input"]["image"]).convert("RGB").resize((300, 300))
        overlay = ImageDraw.Draw(tile)
        if label["bbox_xyxy_norm"]:
            overlay.rectangle([v * 300 for v in label["bbox_xyxy_norm"]], outline="lime", width=2)
        prediction = json.loads(after_rows[row["sample_id"]]["selection"])
        if prediction["anchor_xy_norm"]:
            px, py = [v * 299 for v in prediction["anchor_xy_norm"]]
            overlay.ellipse((px - 3, py - 3, px + 3, py + 3), fill="red")
        left, top = (i % 4) * 300, (i // 4) * 350
        sheet.paste(tile, (left, top))
        draw.text((left + 4, top + 303), row["target_id"] + " / " + row["variant"], fill="black")
        draw.text(
            (left + 4, top + 318),
            "truth=" + label["visibility"] + " pred=" + prediction["visibility"],
            fill="black",
        )
        draw.text(
            (left + 4, top + 333),
            "target_hit=" + str(details[row["sample_id"]]["anchor_on_target"]),
            fill="black",
        )
    sheet.save(args.evaluation / "all_test_queries.png")
    print("SAVED", args.evaluation / "pilot_review.png", args.evaluation / "all_test_queries.png")


if __name__ == "__main__":
    main()
