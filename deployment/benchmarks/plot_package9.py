import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", type=Path, required=True)
    parser.add_argument("--screen", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    dev = json.loads(args.dev.read_text())
    screen = json.loads(args.screen.read_text())
    figure, axes = plt.subplots(1, 3, figsize=(13, 4.3))
    conditions = ["original_full", "policy_full", "policy_compact_input"]
    names = ["Original", "Policy", "Policy + rounded inputs"]
    colors = ["#56799b", "#62977c", "#d69b58"]
    for i, condition in enumerate(conditions):
        axes[0].bar(
            i - 0.17,
            100 * dev["scores"][condition]["semantic_accuracy"],
            width=0.34,
            color=colors[i],
        )
        if condition in screen["scores"]:
            axes[0].bar(
                i + 0.17,
                100 * screen["scores"][condition]["semantic_accuracy"],
                width=0.34,
                color=colors[i],
                alpha=0.45,
                hatch="//",
            )
    axes[0].set_ylim(0, 100)
    axes[0].axhline(90, color="#ba4b4b", linestyle="--", linewidth=1)
    axes[0].set_ylabel("Correct route + all moved objects (%)")
    axes[0].set_title("Solid: dev 20; hatched: new screen 12")
    totals = [
        dev["measures"][c]["input_tokens"] + dev["measures"][c]["output_tokens"] for c in conditions
    ]
    axes[1].bar(range(3), totals, color=colors)
    axes[1].set_ylabel("All input + output tokens, 20 calls")
    axes[1].set_title("Input rounding cuts token count")
    durations = [dev["measures"][c]["latency_s"]["p50"] for c in conditions]
    axes[2].bar(range(3), durations, color=colors)
    axes[2].set_ylabel("Node-local p50 seconds")
    axes[2].set_title("Reliability gate still fails")
    for axis in axes:
        axis.set_xticks(range(3), names, rotation=15, ha="right")
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("Coder4B protocol/input ablation: no robot deployment approved")
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.out, dpi=180)
    plt.close(figure)


if __name__ == "__main__":
    main()
