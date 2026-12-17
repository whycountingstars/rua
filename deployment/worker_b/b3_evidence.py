import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def rows(folder):
    return [json.loads(x) for x in (folder / "predictions.jsonl").read_text().splitlines()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--evaluation", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads((args.evaluation / "summary.json").read_text())
    details = json.loads((args.evaluation / "details.json").read_text())
    predictions = rows(args.run)
    baseline = {r["sample_id"]: r for r in rows(args.baseline)}
    full = {r["sample_id"]: r for r in predictions if r["condition"] == "full"}
    compact = {r["sample_id"]: r for r in predictions if r["condition"] == "compact"}
    assert set(full) == set(compact) == set(baseline)
    scored = {(d["sample_id"], d["condition"]): d for d in details}
    comparisons = []
    for sample_id, prediction in full.items():
        old = baseline[sample_id]
        comparisons.append(
            dict(
                sample_id=sample_id,
                same_pixel=prediction["pixel_sha256"] == old["pixel_sha256"],
                exact_full_text=prediction["raw"] == old["selection"],
                full_correct=scored[sample_id, "full"]["semantic_correct"],
                compact_correct=scored[sample_id, "compact"]["semantic_correct"],
                truth_visible=scored[sample_id, "full"]["truth_visible"],
                full_text=prediction["raw"],
                compact_text=compact[sample_id]["raw"],
                wall_ratio=compact[sample_id]["latency_s"] / prediction["latency_s"],
            )
        )
    audit = dict(
        baseline=str(args.baseline),
        same_pixels=sum(r["same_pixel"] for r in comparisons),
        exact_full_text=sum(r["exact_full_text"] for r in comparisons),
        comparisons=comparisons,
    )
    path = args.evaluation / "paired_audit.json"
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(audit, indent=2))
    lines = ["# B3 paired responses", "", "All 24 fixed pairs; raw text is not repaired.", ""]
    for row in comparisons:
        lines.extend(
            [
                f"## {row['sample_id']}",
                "",
                f"Visible truth: {row['truth_visible']}; full/compact correct: "
                f"{row['full_correct']}/{row['compact_correct']}",
                "",
                "Full:",
                "```text",
                row["full_text"],
                "```",
                "Compact:",
                "```text",
                row["compact_text"],
                "```",
                "",
            ]
        )
    (args.evaluation / "responses.md").write_text("\n".join(lines))
    results = report["results"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    names = ["full", "compact"]
    bottom = [0.0, 0.0]
    for key, label in [
        ("preprocess_s", "CPU preprocessing"),
        ("transfer_s", "Host to GPU"),
        ("first_token_s", "Generate to first token"),
        ("decode_after_first_s", "Remaining decode"),
        ("text_decode_s", "Text decode"),
    ]:
        values = [results[n]["timing"][key]["mean"] for n in names]
        axes[0].bar(names, values, bottom=bottom, label=label)
        bottom = [b + v for b, v in zip(bottom, values, strict=True)]
    axes[0].set(ylabel="Mean synchronized model wall time (seconds)", title="Time per query")
    axes[0].legend(fontsize=7)
    for offset, key, label, denom in [
        (-0.2, "visible_hits", "Visible hits / 18", 18),
        (0.2, "semantic_correct", "All correct / 24", 24),
    ]:
        values = [results[n][key] / denom for n in names]
        bars = axes[1].bar([i + offset for i in range(2)], values, width=0.38, label=label)
        axes[1].bar_label(bars, labels=[f"{results[n][key]}/{denom}" for n in names])
    axes[1].set(xticks=[0, 1], xticklabels=names, ylim=(0, 1), title="Quality on known queries")
    axes[1].legend(fontsize=8)
    fig.suptitle("B3: output compression reduces decode time but loses visible target hits")
    fig.savefig(args.evaluation / "latency_quality.png", dpi=180)
    plt.close(fig)
    print(json.dumps({k: v for k, v in audit.items() if k != "comparisons"}))


if __name__ == "__main__":
    main()
