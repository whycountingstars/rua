import argparse
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    results = json.loads((args.evaluation / "summary.json").read_text())["results"]
    details = json.loads((args.evaluation / "details.json").read_text())
    report = {}
    for condition in results:
        rows = [r for r in details if r["condition"] == condition and r["pixels"]]
        sizes, lower = {}, 0
        for upper in [4, 16, 64, 256, 1024, 1000000]:
            selected = [r for r in rows if lower < r["pixels"] <= upper]
            sizes[f"{lower + 1}..{upper}"] = dict(
                visible=len(selected), hits=sum(r["hit"] for r in selected),
                wrong=sum(not r["hit"] and not r["refused"] for r in selected),
            )
            lower = upper
        report[condition] = dict(
            sizes=sizes,
            missed_by_target=dict(Counter(r["target"] for r in rows if not r["hit"])),
        )
    (args.out / "breakdown.json").write_text(json.dumps(report, indent=2))
    names = list(results)
    labels = ["640", "1024", "1280", "640 + fixed tiles"]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), layout="constrained")
    for axis, key, title in [
        (axes[0], "hits", "Correct visible points / 892"),
        (axes[1], "wrong", "Wrong visible points / 892"),
    ]:
        values = [results[n][key] for n in names]
        bars = axis.bar(labels, values, color=["#238b45", "#6baed6", "#3182bd", "#9ecae1"])
        axis.bar_label(bars)
        axis.set_title(title)
        axis.tick_params(axis="x", rotation=20)
    times = [results[n]["latency_s"]["p50"] * 1000 for n in names]
    bars = axes[2].bar(labels, times, color="#756bb1")
    axes[2].bar_label(bars, fmt="%.1f")
    axes[2].set_title("Warm model pipeline p50 (ms)")
    axes[2].tick_params(axis="x", rotation=20)
    fig.suptitle(
        "Frozen r2, task8 validation: larger inputs and fixed crops do not improve reliability"
    )
    fig.savefig(args.out / "quality_latency.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    main()
