import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
from entity_plan import ENTITY_ALIASES

BENCH_ALIASES = {
    "akita_black_bowl": "black_bowl",
    "black_book": "book",
    "chefmate_8_frypan": "frying_pan",
    "milk": "milk_carton",
}


def extract(raw, aliases=None):
    value = json.loads(raw) if isinstance(raw, str) else raw
    if (
        not isinstance(value, dict)
        or set(value) != {"targets"}
        or not isinstance(value["targets"], list)
    ):
        raise ValueError("Exact JSON targets list required")
    targets = value["targets"]
    if any(not isinstance(t, str) or re.fullmatch(r"[a-z][a-z0-9_]*", t) is None for t in targets):
        raise ValueError("Snake-case object strings required")
    normalized = [(aliases or {}).get(t, t) for t in targets]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Duplicate canonical target")
    return normalized


def evaluate(labels, rows, aliases=None, expected_conditions=None):
    gold = {r["packet_id"]: r for r in labels}
    if len(gold) != len(labels):
        raise ValueError("Duplicate label ID")
    observed = {r["condition"] for r in rows}
    conditions = list(expected_conditions) if expected_conditions else sorted(observed)
    if expected_conditions and observed - set(expected_conditions):
        raise ValueError("Unexpected condition")
    if not conditions:
        raise ValueError("No actual model responses")
    details = []
    summary = {}
    for condition in conditions:
        selected = [r for r in rows if r["condition"] == condition]
        lookup = {r["packet_id"]: r for r in selected}
        if len(lookup) != len(selected) or set(lookup) - set(gold):
            raise ValueError("Duplicate or unknown prediction")
        for key, label in gold.items():
            row = lookup.get(key, {})
            result = dict(
                packet_id=key,
                condition=condition,
                valid=False,
                correct=False,
                group=label.get("family", label.get("template_id", "unknown")),
                missing=not bool(row),
            )
            try:
                targets = extract(row.get("raw", ""), aliases)
                expected = [(aliases or {}).get(t, t) for t in label["targets"]]
                result.update(valid=True, correct=set(targets) == set(expected), targets=targets)
            except (ValueError, TypeError):
                pass
            details.append(result)
        items = [d for d in details if d["condition"] == condition]
        groups = defaultdict(list)
        for item in items:
            groups[item["group"]].append(item["correct"])
        measured = [
            r["latency_s"] for r in selected if isinstance(r.get("latency_s"), (int, float))
        ]
        result = dict(
            correct=sum(d["correct"] for d in items),
            valid=sum(d["valid"] for d in items),
            total=len(gold),
            missing=sum(d["missing"] for d in items),
            accuracy=sum(d["correct"] for d in items) / len(gold),
            per_group={g: dict(correct=sum(v), total=len(v)) for g, v in groups.items()},
            latency_s=dict(
                p50=float(np.median(measured)) if measured else None,
                p95=float(np.percentile(measured, 95)) if measured else None,
                total=sum(measured) if measured else None,
                samples=len(measured),
            ),
            errors=sum(bool(r.get("error")) for r in selected),
        )
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage = [(r.get("usage") or {}).get(field) for r in selected]
            known = [u for u in usage if isinstance(u, int) and not isinstance(u, bool)]
            result[field] = sum(known) if known else None
            result[field + "_missing"] = len(gold) - len(known)
        summary[condition] = result
    return dict(
        summary=summary,
        details=details,
        aliases=aliases or {},
        deployed=False,
        robot_task_success_measured=False,
        real_world_90_percent_proven=False,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--regression", action="store_true")
    parser.add_argument("--conditions", nargs="+", default=["baseline", "adapter"])
    args = parser.parse_args()
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    rows = [json.loads(s) for s in args.predictions.read_text(encoding="utf-8").splitlines()]
    if args.benchmark and args.regression:
        parser.error("Select one scoring alias profile")
    aliases = ENTITY_ALIASES if args.regression else BENCH_ALIASES if args.benchmark else None
    result = evaluate(labels, rows, aliases, args.conditions)
    result["raw_sha256"] = hashlib.sha256(args.predictions.read_bytes()).hexdigest()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "scores.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
