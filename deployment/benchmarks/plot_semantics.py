import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    result = json.loads(args.summary.read_text())
    variants = ("full", "compact")
    colors = ("#4169a1", "#df8e43")
    figure, axes = plt.subplots(1, 3, figsize=(12, 4))
    values = [result["scores"][v]["semantic_accuracy"] * 100 for v in variants]
    axes[0].bar(variants, values, color=colors)
    axes[0].set_ylim(0, 100)
    axes[0].set_ylabel("Correct route + all targets (%)")
    axes[0].set_title("Quality: 20 development inputs")
    for i, value in enumerate(values):
        axes[0].text(i, value + 2, f"{value:.0f}%", ha="center")
    first = [result["measures"][v]["first_token_s"]["p50"] for v in variants]
    decode = [result["measures"][v]["decode_after_first_s"]["p50"] for v in variants]
    axes[1].bar(variants, first, color="#6c8c70", label="TTFT")
    axes[1].bar(variants, decode, bottom=first, color="#95b5cc", label="After first token")
    axes[1].set_ylabel("Seconds (component medians)")
    axes[1].set_title("Node-local generation timing")
    axes[1].legend(frameon=False)
    incoming = [result["measures"][v]["input_tokens"] for v in variants]
    outgoing = [result["measures"][v]["output_tokens"] for v in variants]
    axes[2].bar(variants, incoming, color="#6e87a3", label="Input")
    axes[2].bar(variants, outgoing, bottom=incoming, color="#df8e43", label="Output")
    axes[2].set_ylabel("Tokens, 20 calls per condition")
    axes[2].set_title("Total tokens barely changed")
    axes[2].legend(frameon=False)
    for axis in axes:
        axis.spines[["top", "right"]].set_visible(False)
    figure.suptitle("Coder4B: shorter protocol fails the reliability gate")
    figure.text(
        0.5,
        0.01,
        "Text route classification only; no robot actions or task-success claim.",
        ha="center",
        fontsize=9,
    )
    figure.tight_layout(rect=(0, 0.04, 1, 0.94))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.out, dpi=180)
    plt.close(figure)


if __name__ == "__main__":
    main()
