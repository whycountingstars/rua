import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.summary.read_text(encoding="utf-8"))
    groups = report["groups"]
    conditions = list(next(iter(groups.values()))["scores"])
    names = list(groups)
    x = np.arange(len(names))
    args.out.mkdir(exist_ok=False)
    figure, axes = plt.subplots(1, 3, figsize=(17, 5))
    for condition, offset, color in zip(
        conditions, [-0.18, 0.18], ["#536984", "#239782"], strict=True
    ):
        values = [100 * groups[g]["scores"][condition]["accuracy"] for g in names]
        bars = axes[0].bar(x + offset, values, 0.34, color=color, label=condition)
        for bar, name in zip(bars, names, strict=True):
            score = groups[name]["scores"][condition]
            axes[0].text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + (1 if offset < 0 else 8),
                f"{score['correct']}/{score['total']}",
                ha="center",
                fontsize=8,
            )
    axes[0].axhline(90, color="#bd692f", linestyle="--", linewidth=1)
    axes[0].set(ylim=(0, 112), ylabel="Exact moved-entity accuracy (%)", title="Quality by group")
    axes[0].legend(loc="lower right")
    for axis, field, title, color in [
        (axes[1], "model_wall_ratio", "Sum of instrumented model time", "#7165ad"),
        (axes[2], "total_token_ratio", "Total input + output tokens", "#bd875a"),
    ]:
        values = [groups[g][field] for g in names]
        axis.bar(x, values, color=color)
        axis.axhline(1, color="#777777", linestyle="--")
        axis.axhline(0.1, color="#bd692f", linestyle=":")
        axis.set(title=title, ylabel=conditions[1] + " / " + conditions[0])
        for i, value in enumerate(values):
            axis.text(i, value + 0.02, f"{value:.4f}", ha="center", fontsize=8)
    for axis in axes:
        axis.set_xticks(
            x, [n.replace("_", " ") for n in names], rotation=23, ha="right", fontsize=8
        )
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("Package11 paired entity inference: same GPU, original Torch backend")
    figure.text(
        0.5,
        0.015,
        "Text entities only; correlated samples. Training, load, merge and "
        "experiment condition switching excluded from model-time ratios.",
        ha="center",
        fontsize=9,
    )
    figure.tight_layout(rect=(0, 0.07, 1, 0.94))
    figure.savefig(args.out / "comparison.png", dpi=180)
    plt.close(figure)
    jobs = {r["packet_id"]: r for r in json.loads(args.plan.read_text(encoding="utf-8"))["jobs"]}
    rows = [json.loads(line) for line in args.predictions.read_text(encoding="utf-8").splitlines()]
    keyed = {(r["packet_id"], r["condition"]): r for r in rows}
    lines = [
        "# Package11 incorrect or changed entity outputs",
        "",
        "Frozen scoring unchanged; these are text-role errors, not robot task results.",
        "",
    ]
    for name, group in groups.items():
        lines.extend(["## " + name, ""])
        for pair in group["pairs"]:
            if pair["prior_correct"] and pair["candidate_correct"]:
                continue
            key = pair["packet_id"]
            lines.extend(["### " + key, "", jobs[key]["body"]["messages"][-1]["content"], ""])
            for condition in conditions:
                raw = keyed[(key, condition)].get("raw", "")
                lines.extend([condition, "", "```json", raw, "```", ""])
    (args.out / "errors.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
