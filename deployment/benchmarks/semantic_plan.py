import argparse
import hashlib
import json
from pathlib import Path

from packets import SYSTEM, text_payload

POLICY = (
    "Classify a robot instruction. Return one JSON object with exactly route and targets. "
    "targets is a list of category names of ALL objects that must be moved. "
    "Never include a destination, reference object, drawer or switch unless the instruction "
    "also requires moving that object itself. Contact-only actions have targets: []. "
    "Unsupported objects must still be named in targets; do not drop them. "
    "Normalize an explicitly named category to supported_categories when applicable. "
    "Aliases: bowl=akita_black_bowl, ramekin=glazed_rim_porcelain_ramekin, "
    "white mug=porcelain_mug, cream cheese box=cream_cheese. "
    "For other names replace spaces with underscores; unknown book remains book. "
    "Choose route by the FIRST applicable rule in this priority order: "
    "1 unsupported_target_fallback: ANY object to move is outside supported_categories. "
    "A stove/drawer contact action is NOT an unsupported moved object. "
    "2 plan_sequence: multiple moved objects, or contact action plus pick/place, "
    "or place plus open/close/switch. A single pick-and-place is ONE manipulation. "
    "3 inspect_then_vla: retrieve a target FROM INSIDE a drawer/cabinet; "
    "putting an object ON or INTO a cabinet is not retrieval. "
    "4 direct_vla: only open/close/push a joint or operate a switch, with no object relocation. "
    "5 resolve_instance_then_vla: target is selected by a spatial relation "
    "(between, next to, on another object, from table center). "
    "Use the relation even if only one same-class detection is visible; missing pixels "
    "do not prove unique identity. A destination relation alone does not select the target. "
    "6 approach_then_vla: remaining single supported object relocation. "
    "Do not output coordinates, instance identity, grasp state or completion. "
    "This is instruction routing, not permission to execute. Detections are fallible. "
    "Output JSON only; no explanation."
)


def compress(value):
    return dict(
        instruction=value["instruction"],
        supported_categories=list(value["supported_categories"]),
        observations=[
            dict(
                camera=view["camera"],
                detections=[
                    dict(
                        category=d["category"],
                        confidence=round(d["confidence"], 2),
                        bbox_xyxy=[round(v) for v in d["bbox_xyxy"]],
                        anchor_xy=list(d["anchor_xy"]),
                    )
                    for d in view["detections"]
                ],
            )
            for view in value["observations"]
        ],
    )


def build_jobs(rows, conditions):
    jobs = []
    for index, row in enumerate(rows):
        order = conditions[index % len(conditions) :] + conditions[: index % len(conditions)]
        for condition in order:
            payload = text_payload(row["model_input"])
            if condition == "policy_compact_input":
                payload = compress(payload)
            content = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            jobs.append(
                dict(
                    packet_id=row["packet_id"],
                    condition=condition,
                    body=dict(
                        messages=[
                            dict(
                                role="system",
                                content=SYSTEM if condition == "original_full" else POLICY,
                            ),
                            dict(role="user", content=content),
                        ],
                        max_tokens=192,
                    ),
                    user_payload_sha256=hashlib.sha256(content.encode()).hexdigest(),
                )
            )
    return jobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=["development", "screen"], default="development")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(s) for s in args.inputs.read_text(encoding="utf-8").splitlines()]
    if len({r["packet_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate packet ID")
    conditions = (
        ["original_full", "policy_full", "policy_compact_input"]
        if args.phase == "development"
        else ["policy_full", "policy_compact_input"]
    )
    plan = dict(
        schema="rua.semantic.package9.v1",
        phase=args.phase,
        source_sha256=hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
        packet_ids=[r["packet_id"] for r in rows],
        conditions=conditions,
        temperature=0,
        max_new_tokens=192,
        output_schema={"route": "enum", "targets": "list[str]"},
        conditions_change_output_format=False,
        robot_actions=0,
        jobs=build_jobs(rows, conditions),
        scope=(
            "Instruction route and moved-object categories, not instance identity or task success"
        ),
        scoring_input_access=False,
        caveats=[
            "Development uses previously inspected package8 inputs",
            "Input compression rounds boxes to nearest pixel and confidence to .01",
            "Compression preserves detection counts/categories/order/anchors/camera",
            "New policy changes definitions and priority; old score is a historical comparison",
            "No native success, future state or scoring labels passed to model",
        ],
    )
    (args.out / "plan.json").write_text(
        json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(dict(packets=len(rows), jobs=len(plan["jobs"]), conditions=conditions)))


if __name__ == "__main__":
    main()
