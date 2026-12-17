import ast
import hashlib
import json
import re
import sys
from pathlib import Path

from entity_plan import ENTITY_SYSTEM
from robosuite_preflight import TASKS

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from catalog_coverage import parse_objects  # noqa: E402
from reliability_prepare import scene_signature  # noqa: E402

LIBERO90 = [
    (0, [], "contact_only"),
    (10, ["black_bowl"], "surface_placement"),
    (20, [], "switch"),
    (40, ["frying_pan"], "shelf_placement"),
    (50, ["alphabet_soup"], "basket"),
    (60, ["black_bowl"], "spatial_reference"),
    (70, ["chocolate_pudding"], "relative_placement"),
    (80, ["book"], "caddy_compartment"),
]
PARAPHRASES = {
    "Lift": ("Raise the cube clear of the table.", ["cube"]),
    "Stack": ("Put the red cube on top of the green cube.", ["red_cube"]),
    "Door": ("Use the handle to swing the door open.", []),
    "PickPlaceMilk": (
        "Transfer the milk carton from the source bin to its goal compartment.",
        ["milk_carton"],
    ),
    "NutAssemblyRound": ("Fit the round nut onto the matching peg.", ["round_nut"]),
    "ToolHang": (
        "Put the frame onto the stand and hang the tool from that frame.",
        ["frame", "tool"],
    ),
}


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    out = ROOT / "runs/A_entity_20261204_package10_bench"
    out.mkdir(exist_ok=False)
    labels = []
    for task in TASKS:
        for index, (instruction, targets) in enumerate(
            [(task["instruction"], task["targets"]), PARAPHRASES[task["env"]]]
        ):
            labels.append(
                dict(
                    packet_id=f"robosuite_{task['env']}_{index}",
                    family="robosuite_native",
                    skill=task["skill"],
                    instruction=instruction,
                    targets=targets,
                    instruction_source=(
                        "Hand-authored task description/paraphrase; "
                        "not official language annotation"
                    ),
                    physical_preflight="runs/A_benchmark_20261204_package10_robosuite/"
                    + task["env"],
                    grouping="robosuite_native/" + task["env"],
                )
            )
    base = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
    mapping = ast.literal_eval(
        ast.parse((base / "benchmark/libero_suite_task_map.py").read_text()).body[0].value
    )
    preflight = []
    prior = []
    for folder in ["A_benchmark_20261204_plan", "A_benchmark_20261204_package9_plan"]:
        prior.extend(json.loads((ROOT / "runs" / folder / "plan.json").read_text())["tasks"])
    for index, targets, skill in LIBERO90:
        filename = mapping["libero_90"][index] + ".bddl"
        path = base / "bddl_files/libero_90" / filename
        text = path.read_text()
        language = re.search(r"\(:language\s+([^)]+)\)", text).group(1).strip()
        signature = scene_signature(text)
        labels.append(
            dict(
                packet_id=f"libero90_t{index}",
                family="libero_90",
                skill=skill,
                instruction=language,
                targets=targets,
                bddl=str(path.relative_to(ROOT)),
                bddl_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                grouping="libero_90/" + signature,
                old_selected_scene_overlap=any(t["scene_signature"] == signature for t in prior),
            )
        )
        objects = parse_objects(text)
        initial = base / "init_files/libero_90" / (filename.removesuffix(".bddl") + ".pruned_init")
        preflight.append(
            dict(
                case_id=f"90_t{index}",
                suite="libero_90",
                task=index,
                skill=skill,
                target_categories=[],
                expected_routing="offline_entity_only",
                objects=objects,
                language=language,
                seeds=[43],
                bddl=str(path.relative_to(ROOT)),
                bddl_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                scene_signature=signature,
                split_group="libero_90/bddl:" + hashlib.sha256(path.read_bytes()).hexdigest(),
                init_states_path=str(initial.relative_to(ROOT)),
                init_states_exists=initial.exists(),
                historical_exposure="Not fully indexed; no unexposed claim",
            )
        )
    jobs = [
        dict(
            packet_id=r["packet_id"],
            condition="targets_only",
            body=dict(
                messages=[
                    dict(role="system", content=ENTITY_SYSTEM),
                    dict(role="user", content=r["instruction"]),
                ],
                max_tokens=96,
            ),
        )
        for r in labels
    ]
    write(
        out / "plan.json",
        dict(
            schema="rua.entities.package10.bench.v1",
            jobs=jobs,
            conditions=["targets_only"],
            packet_ids=[r["packet_id"] for r in labels],
            temperature=0,
            model_outputs_seen=False,
            scope=(
                "20 instruction entity queries across two task-definition families; "
                "not robot success"
            ),
            same_engine=True,
            official_complete_benchmark=False,
        ),
    )
    write(out / "scoring.json", labels)
    write(
        out / "preflight_plan.json",
        dict(
            tasks=preflight,
            planned_resets=len(preflight),
            scope="LIBERO90 complementary task preflight; no official complete score",
        ),
    )
    print(
        json.dumps(
            dict(
                instruction_queries=len(jobs),
                libero90_resets=len(preflight),
                robosuite_environments=6,
                old_scene_overlap=sum(r.get("old_selected_scene_overlap", False) for r in labels),
            )
        )
    )


if __name__ == "__main__":
    main()
