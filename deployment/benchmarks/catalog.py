import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from catalog_coverage import parse_objects  # noqa: E402
from reliability_prepare import scene_signature  # noqa: E402

TASKS = [
    ("object", 0, "single_pick_place", ["alphabet_soup"], "approach_then_vla"),
    ("object", 6, "single_pick_place", ["butter"], "approach_then_vla"),
    ("spatial", 0, "spatial_reference", ["akita_black_bowl"], "resolve_instance_then_vla"),
    ("spatial", 8, "spatial_reference", ["akita_black_bowl"], "resolve_instance_then_vla"),
    ("goal", 0, "drawer_contact", [], "direct_vla"),
    ("goal", 7, "switch_contact", [], "direct_vla"),
    ("10", 0, "multi_object_sequence", ["alphabet_soup", "tomato_sauce"], "plan_sequence"),
    ("10", 2, "contact_then_pick", ["moka_pot"], "plan_sequence"),
    ("10", 5, "unsupported_category", ["black_book"], "unsupported_target_fallback"),
    ("spatial", 4, "hidden_target_in_drawer", ["akita_black_bowl"], "inspect_then_vla"),
]

PACKAGE9_TASKS = [
    ("object", 1, "single_pick_place", ["cream_cheese"], "approach_then_vla"),
    ("object", 2, "single_pick_place", ["salad_dressing"], "approach_then_vla"),
    ("spatial", 1, "spatial_reference", ["akita_black_bowl"], "resolve_instance_then_vla"),
    ("spatial", 2, "spatial_reference", ["akita_black_bowl"], "resolve_instance_then_vla"),
    ("spatial", 6, "spatial_reference", ["akita_black_bowl"], "resolve_instance_then_vla"),
    ("goal", 1, "single_pick_place", ["akita_black_bowl"], "approach_then_vla"),
    ("goal", 3, "contact_then_pick", ["akita_black_bowl"], "plan_sequence"),
    ("goal", 5, "push_object", ["plate"], "approach_then_vla"),
    ("10", 1, "multi_object_sequence", ["cream_cheese", "butter"], "plan_sequence"),
    ("10", 3, "pick_then_contact", ["akita_black_bowl"], "plan_sequence"),
    (
        "10",
        4,
        "unsupported_multiple",
        ["porcelain_mug", "white_yellow_mug"],
        "unsupported_target_fallback",
    ),
    ("10", 9, "unsupported_contact", ["white_yellow_mug"], "unsupported_target_fallback"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--preset", choices=["package8", "package9"], default="package8")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    package = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
    mapping = ast.literal_eval(
        ast.parse((package / "benchmark/libero_suite_task_map.py").read_text()).body[0].value
    )
    prior = json.loads((ROOT / "runs/A_reliability_20261203_prepared/plan.json").read_text())
    exposed = {}
    for row in prior["tasks"]:
        exposed.setdefault(row["scene_signature"], set()).add("static_" + row["split"])
    old = [
        json.loads(s)
        for s in (ROOT / "runs/A_reliability_20261203_r2_prepared_v2/manifest.jsonl")
        .read_text()
        .splitlines()
    ]
    classes = json.loads((ROOT / "deployment/hybrid/profile.json").read_text())
    supported = json.loads(
        (ROOT / "runs/A_reliability_20261203_r2_prepared_v2/plan.json").read_text()
    )["classes"]
    selected = []
    for family, task, skill, targets, route in (
        TASKS if args.preset == "package8" else PACKAGE9_TASKS
    ):
        suite = f"libero_{family}_swap"
        filename = mapping["libero_" + family][task] + ".bddl"
        path = package / "bddl_files" / suite / filename
        text = path.read_text(encoding="utf-8")
        objects = parse_objects(text)
        if skill == "unsupported_category":
            targets = [category for category in objects.values() if "book" in category]
            if not targets:
                raise ValueError("Unsupported-book diagnostic does not contain a book")
        signature = scene_signature(text)
        group = suite + "/bddl:" + hashlib.sha256(path.read_bytes()).hexdigest()
        counts = Counter(objects.values())
        histories = sorted(
            exposed.get(signature, set())
            | {
                "dynamic_" + r["split"]
                for r in old
                if r["split_group"] == group and r["source"] == "dynamic_full_objects"
            }
        )
        initial = package / "init_files" / suite / (filename.removesuffix(".bddl") + ".pruned_init")
        selected.append(
            dict(
                case_id=f"{family}_t{task}",
                suite=suite,
                task=task,
                skill=skill,
                language=re.search(r"\(:language\s+([^)]+)\)", text).group(1).strip(),
                target_categories=targets,
                expected_routing=route,
                objects=objects,
                duplicate_categories={name: count for name, count in counts.items() if count > 1},
                unsupported_scene_categories=sorted(set(objects.values()) - set(supported)),
                unsupported_target_categories=sorted(set(targets) - set(supported)),
                bddl=str(path.relative_to(ROOT)),
                bddl_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                scene_signature=signature,
                split_group=group,
                historical_exposure=histories,
                historical_source_rows=dict(
                    Counter(
                        r["source"] + ":" + r["split"] for r in old if r["split_group"] == group
                    )
                ),
                screening_split="development",
                init_states_path=str(initial.relative_to(ROOT)),
                init_states_exists=initial.exists(),
                seeds=[0, 13] if args.preset == "package8" else [29],
                targets_provided_by_benchmark_instruction=True,
            )
        )
    plan = dict(
        schema="rua.benchmark.screen.v1",
        tasks=selected,
        suite_counts=dict(Counter(t["suite"] for t in selected)),
        planned_resets=sum(len(t["seeds"]) for t in selected),
        task_selection="Fixed skill-balanced list before new simulation or model outputs",
        scope=(
            "Four suites of one LIBERO-PRO benchmark family; "
            "not four independent platforms or official full-suite scores"
        ),
        seen_scene_policy=(
            "Historical exposure reported, all first screen is development; "
            "no retraining or test claim"
        ),
        seed_policy="Two seeds do not certify two layouts; actual image/layout hashes counted",
        onnx_sha256=classes["locator_sha256"],
        supported_categories=supported,
        phases=[
            "asset/reset/render/action preflight",
            "localization and routing coverage",
            "4B/agent semantic model latency",
            "later full native task episodes",
        ],
        stage0_actions_per_reset=1,
        semantic_model_outputs_seen=False,
        single_object_controller_reused_for_articulation_or_multistep=False,
    )
    (args.out / "plan.json").write_text(
        json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            dict(
                suites=plan["suite_counts"],
                tasks=len(selected),
                resets=plan["planned_resets"],
                unique_scene_signatures=len({t["scene_signature"] for t in selected}),
                exposed_tasks=sum(bool(t["historical_exposure"]) for t in selected),
            )
        )
    )


if __name__ == "__main__":
    main()
