import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from b3_protocol import parse_compact, score_point

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from dataset import load_dataset  # noqa: E402
from evaluate import score_selection  # noqa: E402


def stats(values):
    return (
        dict(
            p50=float(np.percentile(values, 50)),
            p95=float(np.percentile(values, 95)),
            mean=float(np.mean(values)),
            sum=float(np.sum(values)),
        )
        if values
        else None
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    complete = json.loads((args.run / "complete.json").read_text())
    if not complete["all_requests_complete"] or complete["requests"] != complete["expected"]:
        raise ValueError("Incomplete run cannot be paired-scored")
    predictions = [json.loads(x) for x in (args.run / "predictions.jsonl").read_text().splitlines()]
    plan = json.loads((ROOT / "runs/B3_plan_20261203/plan.json").read_text())
    expected = {s["sample_id"]: s["input"]["pixel_sha256"] for s in plan["samples"]}
    pairs = {(s, c) for s in expected for c in ("full", "compact")}
    actual = [(p["sample_id"], p["condition"]) for p in predictions]
    if len(actual) != 48 or len(set(actual)) != 48 or set(actual) != pairs:
        raise ValueError("Predictions do not match fixed paired plan")
    for prediction in predictions:
        if prediction["pixel_sha256"] != expected[prediction["sample_id"]]:
            raise ValueError("Prediction does not match planned frame")
    data, samples = load_dataset(Path(plan["dataset"]) / "manifest.jsonl")
    samples = {s["sample_id"]: s for s in samples}
    details = []
    for prediction in predictions:
        sample = samples[prediction["sample_id"]]
        label = json.loads((data / sample["annotation"]).read_text())
        if prediction["pixel_sha256"] != label["pixel_sha256"]:
            raise ValueError("Prediction frame mismatch")
        mask = np.load(data / label["mask"], allow_pickle=False)["mask"].astype(bool)
        raw = prediction.get("selection")
        if prediction["condition"] == "full":
            score = score_selection(raw, label, mask)
            score.update(truth_visible=bool(mask.any()))
        else:
            try:
                selection = parse_compact(raw)
                score = score_point(selection, label, mask)
                score.update(format_valid=True, predicted_visibility=selection["visibility"])
            except (ValueError, KeyError, TypeError) as exc:
                score = dict(
                    format_valid=False,
                    truth_visible=bool(mask.any()),
                    anchor_on_target=False,
                    semantic_correct=False,
                    error=str(exc),
                )
        score.update(sample_id=prediction["sample_id"], condition=prediction["condition"])
        details.append(score)
    results = {}
    metrics = [
        "latency_s",
        "preprocess_s",
        "transfer_s",
        "generate_s",
        "text_decode_s",
        "first_token_s",
        "request_to_first_token_s",
        "decode_after_first_s",
    ]
    for condition in ("full", "compact"):
        rows = [r for r in predictions if r["condition"] == condition]
        scored = [d for d in details if d["condition"] == condition]
        if len(rows) != 24 or len({r["sample_id"] for r in rows}) != 24:
            raise ValueError("Expected 24 paired trials")
        visible = [d for d in scored if d["truth_visible"]]
        results[condition] = dict(
            queries=len(rows),
            format_valid=sum(d["format_valid"] for d in scored),
            visible_queries=len(visible),
            visible_hits=sum(d["anchor_on_target"] for d in visible),
            semantic_correct=sum(d["semantic_correct"] for d in scored),
            false_visible=sum(d.get("false_visible", False) for d in scored),
            timing={
                key: stats([r[key] for r in rows if r.get(key) is not None]) for key in metrics
            },
            inter_token_gap_s=stats([gap for r in rows for gap in r.get("inter_token_gaps_s", [])]),
            usage={
                key: sum((r.get("usage") or {}).get(key, 0) for r in rows)
                for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
            usage_missing=sum(r.get("usage") is None for r in rows),
            output_limit_hits=sum(r.get("output_limit_hit", False) for r in rows),
            errors=sum("error" in r for r in rows),
        )
    full = {r["sample_id"]: r for r in details if r["condition"] == "full"}
    transition = Counter(
        f"full_{full[d['sample_id']]['semantic_correct']}_compact_{d['semantic_correct']}"
        for d in details
        if d["condition"] == "compact"
    )
    overhead = json.loads((args.run / "instrumentation.json").read_text())
    if len(overhead) != 6 or any(
        r["streamed_ids"] != r["generated_ids"]
        for r in predictions + overhead
        if r.get("instrumented")
    ):
        raise ValueError("Invalid token timing evidence")
    matched = len({tuple(r["generated_ids"]) for r in overhead}) == 1
    ordinary = [r["generate_s"] for r in overhead if not r["instrumented"]][1:]
    measured = [r["generate_s"] for r in overhead if r["instrumented"]]
    report = dict(
        schema="rua.worker_b.latency_protocol.evaluation.v1",
        results=results,
        paired_semantic_transitions=dict(transition),
        compact_to_full_total_model_wall_ratio=results["compact"]["timing"]["latency_s"]["sum"]
        / results["full"]["timing"]["latency_s"]["sum"],
        instrumentation=dict(
            tokens_identical=matched,
            ordinary_hot_generate_s=stats(ordinary),
            instrumented_generate_s=stats(measured),
            small_nonvisual_probe_only=True,
        ),
        accounting=dict(
            known_requests=len(predictions) + len(overhead),
            usage={
                key: sum((r.get("usage") or {}).get(key, 0) for r in predictions + overhead)
                for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
            usage_missing=sum(r.get("usage") is None for r in predictions + overhead),
            known_request_wall_s=sum(r.get("latency_s", 0) for r in predictions + overhead),
            excludes="Model load/residency, uploads, failed guards, agent and A work; not money",
        ),
        no_bbox_fabricated_for_compact=True,
        end_to_end_latency_target_proven=False,
        limitations=[
            "Node-local model measurements; no planner, network, robot motion or task success",
            "Streamer synchronizes each token and introduces measurement overhead",
            "Known 24 queries/6 images, not an unseen accuracy benchmark",
            "Compact protocol changes output contract and prompt; no IoU comparison",
            "No accepting stale frames or replacing unknown identity with verified status",
        ],
    )
    args.out.mkdir(exist_ok=False)
    (args.out / "summary.json").write_text(json.dumps(report, indent=2))
    (args.out / "details.json").write_text(json.dumps(details, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
