import argparse
import hashlib
import json
from pathlib import Path

from entity_advisor import InstructionEntityCache
from entity_plan import ENTITY_ALIASES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--weights-manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    metadata = json.loads(args.weights_manifest.read_text())
    weights = [r for r in metadata["files"] if r["name"].endswith(".safetensors")]
    if not weights or any("sha256" not in r for r in weights):
        raise ValueError("Pinned weight manifest required")
    identity = hashlib.sha256(json.dumps(weights, sort_keys=True).encode()).hexdigest()
    cache = InstructionEntityCache(identity)
    labels = json.loads((args.plan / "scoring.json").read_text())
    rows = {
        r["packet_id"]: r
        for r in [json.loads(s) for s in (args.run / "predictions.jsonl").read_text().splitlines()]
    }
    hits = misses = invalid = correct = 0
    details = []
    for label in labels:
        text, supported = label["instruction"], label["supported_categories"]
        advice = cache.lookup(text, supported)
        hit = advice is not None
        hits += hit
        if not hit:
            misses += 1
            try:
                advice = cache.record(
                    text, supported, rows[label["packet_id"]]["raw"], text, identity
                )
            except (ValueError, KeyError, TypeError):
                invalid += 1
        target_set = {ENTITY_ALIASES.get(t, t) for t in label["targets"]}
        match = bool(
            advice
            and set(advice["targets"]) == target_set
            and advice["proposed_route"] == label["route"]
        )
        correct += match
        details.append(
            dict(
                packet_id=label["packet_id"],
                cache_hit=hit,
                semantic_correct=match,
                actionable=False,
            )
        )
    result = dict(
        observations=len(labels),
        cache_hits=hits,
        cache_misses=misses,
        invalid_responses_not_cached=invalid,
        combined_correct=correct,
        actual_model_calls_in_this_replay=0,
        raw_model_rows_referenced=len(rows),
        hypothetical_model_query_count_with_cache=misses,
        weight_manifest_identity_sha256=identity,
        weight_manifest_is_historical_not_new_runtime_rehash=True,
        scope="Offline instruction-cache replay; not measured live call savings or robot speed",
        coordinates_or_completion_cached=False,
        robot_actions=0,
        details=details,
    )
    (args.out / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "details"}, indent=2))


if __name__ == "__main__":
    main()
