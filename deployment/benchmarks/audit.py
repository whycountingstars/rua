import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--packets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads((args.preflight / "plan.json").read_text(encoding="utf-8"))
    packets = [
        json.loads(s)
        for s in (args.packets / "model_inputs/semantic_inputs.jsonl").read_text().splitlines()
    ]
    scores = json.loads((args.packets / "scoring_localization.json").read_text())
    cases, binding_errors = [], []
    for case in plan["tasks"]:
        rows = []
        rounded_layouts = []
        bddl = (Path(__file__).absolute().parents[2] / case["bddl"]).read_text()
        goal = bddl[bddl.find("(:goal") :]
        goal_objects = re.findall(r"\b\w+_\d+\b", goal)
        target_instance = next(
            (
                name
                for name in goal_objects
                if case["objects"].get(name) in case["target_categories"]
            ),
            None,
        )
        target_identity = []
        for seed in case["seeds"]:
            episode = f"{case['case_id']}_s{seed}"
            source = args.preflight / episode
            result = json.loads((source / "result.json").read_text())
            if result["status"] != "passed":
                continue
            scene = json.loads((source / "scoring_scene.json").read_text())
            rounded = {
                name: np.round(pos, 3).tolist()
                for name, pos in scene["object_positions_world_m"].items()
            }
            rounded_layouts.append(
                hashlib.sha256(json.dumps(rounded, sort_keys=True).encode()).hexdigest()
            )
            packet = next(p for p in packets if p["packet_id"] == episode)
            for view, image in zip(
                packet["model_input"]["observations"], packet["images"], strict=True
            ):
                rgb = np.asarray(Image.open(args.packets / "model_inputs" / image["rgb"]))
                actual = hashlib.sha256(rgb.tobytes()).hexdigest()
                if actual != view["pixel_sha256"] or actual != image["pixel_sha256"]:
                    binding_errors.append(episode + "/" + image["camera"])
            rows.extend(s for s in scores if s["packet_id"] == episode)
            for row in scores:
                if row["packet_id"] == episode and row["target_id"] == target_instance:
                    target_identity.append(row)
        visible = [r for r in rows if r["supported"] and r["visible"]]
        hidden = [r for r in rows if r["supported"] and not r["visible"]]
        cases.append(
            dict(
                case_id=case["case_id"],
                suite=case["suite"],
                skill=case["skill"],
                resets=len(rounded_layouts),
                unique_layouts_at_1mm=len(set(rounded_layouts)),
                supported_visible=len(visible),
                visible_anchor_hits=sum(r["any_anchor_hit"] for r in visible),
                invisible_same_category_candidates=sum(r["candidates"] > 0 for r in hidden),
                invisible_instances=len(hidden),
                scoring_primary_goal_instance=target_instance,
                primary_goal_visible_views=sum(r["visible"] for r in target_identity),
                primary_goal_unique_candidate_wrong=sum(
                    r["unique_candidate_returned"] and not r["unique_candidate_hit"]
                    for r in target_identity
                ),
                duplicate_categories=case["duplicate_categories"],
                unsupported_target_categories=case["unsupported_target_categories"],
            )
        )
    summary = dict(
        cases=cases,
        suites=dict(Counter(c["suite"] for c in cases)),
        image_binding_errors=binding_errors,
        all_packets_match_plan=len(packets) == plan["planned_resets"],
        caveats=[
            "Scene layouts compared at 1mm; exact physics hashes can differ below useful precision",
            (
                "Same-category candidates for invisible instances "
                "are not necessarily detector false positives"
            ),
            "Primary goal instance is scoring only; multi-step goals require all predicates",
            "Spatial or drawer disambiguation remains pending even when category localization hits",
            (
                "Semantic route test is instruction classification, "
                "not a full agent or task success test"
            ),
        ],
    )
    (args.out / "audit.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
