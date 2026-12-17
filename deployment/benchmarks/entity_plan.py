import argparse
import hashlib
import json
import re
from pathlib import Path

ENTITY_SYSTEM = (
    "Extract the objects that the robot must relocate. "
    'Return JSON only: {"targets":["object_name"]}. '
    "Include ALL moved objects. Exclude destinations, reference objects, and switches or doors "
    "that are only opened, closed or turned on. Opening a drawer or turning on a stove alone "
    'has no moved object: {"targets":[]}. A pot placed on a stove is moved; the stove is not. '
    "Keep unknown objects such as a book. Use the object words in the instruction, lowercase "
    'with underscores, without "the". Keep color words. Remove packaging word "box". '
    "Do not output a route, position, instance number or explanation."
)

ENTITY_ALIASES = {
    "bowl": "akita_black_bowl",
    "black_bowl": "akita_black_bowl",
    "akita_black_bowl": "akita_black_bowl",
    "white_mug": "porcelain_mug",
    "yellow_and_white_mug": "white_yellow_mug",
    "white_and_yellow_mug": "white_yellow_mug",
    "cream_cheese_box": "cream_cheese",
    "book": "black_book",
}


def parse_entities(raw):
    value = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(value, dict) or set(value) != {"targets"}:
        raise ValueError("Exact targets field required")
    targets = value["targets"]
    if not isinstance(targets, list) or any(
        not isinstance(t, str) or re.fullmatch(r"[a-z][a-z0-9_]*", t) is None for t in targets
    ):
        raise ValueError("Text targets list required")
    normalized = [ENTITY_ALIASES.get(t, t) for t in targets]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Duplicate canonical target")
    return normalized


def agent_route(instruction, targets, supported):
    text = instruction.lower()
    if any(t not in supported for t in targets):
        return "unsupported_target_fallback"
    contact = any(token in text for token in ("turn on", "open ", "close "))
    if len(targets) > 1 or (targets and contact):
        return "plan_sequence"
    if targets and any(token in text for token in ("in the top layer", "in the top drawer")):
        return "inspect_then_vla"
    if not targets and contact:
        return "direct_vla"
    if targets and (
        any(token in text for token in ("between", "next to", "from table center"))
        or text.startswith("pick the akita black bowl on ")
    ):
        return "resolve_instance_then_vla"
    if len(targets) == 1:
        return "approach_then_vla"
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", type=Path, required=True)
    parser.add_argument("--screen", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    jobs, scoring, sources = [], [], {}
    for phase, source in (("development", args.dev), ("screen", args.screen)):
        inputs = source / "model_inputs/semantic_inputs.jsonl"
        rows = [json.loads(s) for s in inputs.read_text(encoding="utf-8").splitlines()]
        labels = {
            r["packet_id"]: r for r in json.loads((source / "scoring_semantics.json").read_text())
        }
        sources[phase] = hashlib.sha256(inputs.read_bytes()).hexdigest()
        for row in rows:
            instruction = row["model_input"]["instruction"]
            body = dict(
                messages=[
                    dict(role="system", content=ENTITY_SYSTEM),
                    dict(role="user", content=instruction),
                ],
                max_tokens=96,
            )
            jobs.append(dict(packet_id=row["packet_id"], condition="targets_only", body=body))
            scoring.append(
                dict(
                    **labels[row["packet_id"]],
                    phase=phase,
                    supported_categories=row["model_input"]["supported_categories"],
                    instruction=instruction,
                )
            )
    plan = dict(
        schema="rua.entities.package9.v1",
        jobs=jobs,
        conditions=["targets_only"],
        packet_ids=[j["packet_id"] for j in jobs],
        temperature=0,
        source_sha256=sources,
        robot_actions=0,
        scope="Instruction entity extraction only; deterministic agent routing separate",
        new_screen_outputs_viewed_before_freeze=False,
        not_a_single_factor_vs_route_prompt=True,
        observations_removed_because_scope_is_instruction_entities=True,
    )
    (args.out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    (args.out / "scoring.json").write_text(json.dumps(scoring, indent=2), encoding="utf-8")
    (args.out / "aliases.json").write_text(json.dumps(ENTITY_ALIASES, indent=2), encoding="utf-8")
    print(json.dumps(dict(jobs=len(jobs), sources=sources)))


if __name__ == "__main__":
    main()
