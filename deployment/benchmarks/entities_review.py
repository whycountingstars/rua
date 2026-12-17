import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from entity_plan import ENTITY_ALIASES, agent_route, parse_entities
from semantic_acceptance import wilson


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    labels = json.loads((args.plan / "scoring.json").read_text(encoding="utf-8"))
    expected = {r["packet_id"]: r for r in labels}
    path = args.run / "predictions.jsonl"
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    by_id = {r["packet_id"]: r for r in rows}
    if len(by_id) != len(rows) or set(by_id) - set(expected):
        raise ValueError("Duplicate or unknown packet")
    details = []
    for label in labels:
        row = by_id.get(label["packet_id"], {})
        result = dict(
            packet_id=label["packet_id"],
            phase=label["phase"],
            skill=label["skill"],
            valid=False,
            entities_correct=False,
            agent_route_correct=False,
            combined_correct=False,
            actionable=False,
            source="model_entities_plus_rule_agent",
        )
        try:
            targets = parse_entities(row.get("raw", ""))
            gold = [ENTITY_ALIASES.get(t, t) for t in label["targets"]]
            route = agent_route(label["instruction"], targets, label["supported_categories"])
            result.update(
                valid=True,
                targets=targets,
                agent_route=route,
                entities_correct=set(targets) == set(gold),
                agent_route_correct=route == label["route"],
            )
            result["combined_correct"] = (
                result["entities_correct"] and result["agent_route_correct"]
            )
        except (ValueError, TypeError, KeyError):
            pass
        details.append(result)
    summary = {}
    for phase in ("development", "screen"):
        subset = [d for d in details if d["phase"] == phase]
        ids = {d["packet_id"] for d in subset}
        measured = [r for r in rows if r["packet_id"] in ids]
        count = len(subset)
        values = {
            name: sum(d[name] for d in subset)
            for name in ("valid", "entities_correct", "agent_route_correct", "combined_correct")
        }
        values.update(
            total=count,
            entity_accuracy=values["entities_correct"] / count,
            combined_accuracy=values["combined_correct"] / count,
            combined_wilson=wilson(values["combined_correct"], count),
            missing_predictions=count - len(measured),
        )
        timings = [r["latency_s"] for r in measured if r.get("latency_s") is not None]
        values["latency_s"] = dict(
            p50=float(np.median(timings)) if timings else None,
            p95=float(np.percentile(timings, 95)) if timings else None,
            total=sum(timings) if timings else None,
            samples=len(timings),
        )
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage = [(r.get("usage") or {}).get(field) for r in measured]
            known = [u for u in usage if isinstance(u, int) and not isinstance(u, bool)]
            values[field] = sum(known) if known else None
            values[field + "_missing"] = count - len(known)
        values["per_skill"] = {
            name: dict(
                correct=sum(d["combined_correct"] for d in subset if d["skill"] == name),
                total=sum(d["skill"] == name for d in subset),
            )
            for name in sorted({d["skill"] for d in subset})
        }
        summary[phase] = values
    output = dict(
        phases=summary,
        details=details,
        model_requests=len(rows),
        robot_actions=0,
        input_scope="Instruction only; no image or detector observations",
        agent_scope="Fixed lexical route policy, no instance identity or control actions",
        deployed=False,
        real_world_90_percent_proven=False,
        aliases=ENTITY_ALIASES,
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        caveat=(
            "Role/input/output changed together; not single-factor speed or complete robot success"
        ),
    )
    (args.out / "summary.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
