import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads((args.review / "summary.json").read_text())
    pairs = report["pairs"]
    x = np.arange(len(pairs))
    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    for offset, label, field, color in [
        (-0.18, "VLA only", "baseline", "#777b88"),
        (0.18, "Perception + agent handoff + VLA", "hybrid", "#2563a6"),
    ]:
        for ax, metric in zip(axes, ["control_s", "vla_calls"], strict=True):
            values = [p[field][metric] for p in pairs]
            bars = ax.bar(x + offset, values, width=0.36, color=color, label=label)
            ax.bar_label(
                bars,
                labels=[
                    (f"{value:.1f}" if metric == "control_s" else str(value))
                    + ("\nfailed" if not pair[field]["environment_success"] else "")
                    for pair, value in zip(pairs, values, strict=True)
                ],
                padding=3,
            )
            ax.set_xticks(x, ["Task " + str(p["task"]) for p in pairs])
            ax.spines[["top", "right"]].set_visible(False)
            ax.set_ylim(0, max(ax.get_ylim()[1], max(values) * 1.18))
    axes[0].set_ylabel("Task control time (seconds)")
    axes[1].set_ylabel("Remote VLA requests")
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="lower center", ncol=2, frameon=False)
    figure.suptitle("Two development tasks; same initial state and compression relay")
    figure.text(
        0.5,
        0.01,
        (
            "Includes perception, motion, VLA RPC; excludes reset/load. "
            "No generalization or 10x claim."
        ),
        ha="center",
        fontsize=8,
    )
    figure.tight_layout(rect=(0, 0.10, 1, 0.95))
    figure.savefig(args.review / "task_latency.png", dpi=160)
    plt.close(figure)


if __name__ == "__main__":
    main()
