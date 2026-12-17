import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    summary = json.loads((args.review / "summary.json").read_text(encoding="utf-8"))
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    instructions = {r["packet_id"]: r["body"]["messages"][-1]["content"] for r in plan["jobs"]}
    groups = ["validation", "test", "benchmark", "regression"]
    labels = [
        "Validation (54)",
        "Synthetic test (113)",
        "Task descriptions (20)",
        "Historical (32)",
    ]
    x = np.arange(len(groups))
    args.out.mkdir(exist_ok=False)
    figure, axes = plt.subplots(1, 3, figsize=(16, 5))
    for condition, offset, color in [("baseline", -0.18, "#536984"), ("adapter", 0.18, "#239782")]:
        values = [100 * summary[group]["scores"][condition]["accuracy"] for group in groups]
        bars = axes[0].bar(x + offset, values, 0.34, label=condition, color=color)
        for bar, group in zip(bars, groups, strict=True):
            score = summary[group]["scores"][condition]
            axes[0].text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 1,
                f"{score['correct']}/{score['total']}",
                ha="center",
                fontsize=8,
            )
    axes[0].axhline(90, color="#bd692f", linestyle="--", linewidth=1)
    axes[0].set(
        ylim=(0, 112), ylabel="Exact entity accuracy (%)", title="Quality by evaluation group"
    )
    axes[0].legend(loc="lower right")
    ratios = [summary[group]["model_wall_ratio"] for group in groups]
    axes[1].bar(x, ratios, color="#7165ad")
    axes[1].axhline(1, color="#777777", linestyle="--")
    axes[1].axhline(0.1, color="#bd692f", linestyle=":")
    axes[1].set(ylabel="Adapter / baseline", title="Sum of instrumented model time")
    for i, value in enumerate(ratios):
        axes[1].text(i, value + 0.02, f"{value:.3f}", ha="center", fontsize=9)
    token_ratios = [summary[group]["total_token_ratio"] for group in groups]
    axes[2].bar(x, token_ratios, color="#bd875a")
    axes[2].axhline(1, color="#777777", linestyle="--")
    axes[2].axhline(0.1, color="#bd692f", linestyle=":")
    axes[2].set(ylabel="Adapter / baseline", title="Total input + output tokens")
    for i, value in enumerate(token_ratios):
        axes[2].text(i, value + 0.02, f"{value:.4f}", ha="center", fontsize=9)
    for axis in axes:
        axis.set_xticks(x, labels, rotation=22, ha="right", fontsize=8)
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle(
        "Fixed step100 entity LoRA: same RTX2080Ti, same inputs, original Torch backend"
    )
    figure.text(
        0.5,
        0.015,
        "Text entity extraction only. Correlated descriptions; no localization or robot success. "
        "Training / loading excluded from inference ratios.",
        ha="center",
        fontsize=9,
    )
    figure.tight_layout(rect=(0, 0.06, 1, 0.94))
    figure.savefig(args.out / "quality_latency_tokens.png", dpi=180)
    plt.close(figure)
    lines = [
        "# Fixed step100 entity comparison errors",
        "",
        "Text extraction only; original labels and responses preserved. "
        "These errors do not change this run's frozen scoring.",
        "",
    ]
    for group in groups[1:]:
        data = summary[group]
        details = {(r["packet_id"], r["condition"]): r for r in data["details"]}
        raw = {
            (r["packet_id"], r["condition"]): r["raw"]
            for r in [
                json.loads(line)
                for line in (args.review / (group + "_predictions.jsonl"))
                .read_text(encoding="utf-8")
                .splitlines()
            ]
        }
        lines.extend(["## " + group, ""])
        for pair in data["pairs"]:
            key = pair["packet_id"]
            if pair["baseline_correct"] and pair["adapter_correct"]:
                continue
            lines.extend(["### " + key, "", instructions[key], ""])
            for condition in ["baseline", "adapter"]:
                lines.extend(
                    [
                        f"{condition}: correct={details[(key, condition)]['correct']}",
                        "",
                        "```json",
                        raw[(key, condition)],
                        "```",
                        "",
                    ]
                )
    (args.out / "errors.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
