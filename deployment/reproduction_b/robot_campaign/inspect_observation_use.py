import argparse
import ast
import copy
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location(
        "B_original_validate", args.source / "runtime/validate.py"
    )
    validate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validate)
    inventory = []
    for file in sorted((args.source / "frozen_skills").glob("*/skills.py")):
        data = file.read_bytes()
        tree = ast.parse(data.decode("utf-8"))
        functions = []
        for function in tree.body:
            if not isinstance(function, ast.FunctionDef):
                continue
            literals = [
                node.value
                for node in ast.walk(function)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
            ]
            observation_lines = [
                node.lineno
                for node in ast.walk(function)
                if isinstance(node, ast.Attribute) and node.attr == "observe"
            ]
            if observation_lines or any(
                value in literals for value in ("roles", "category", "clip_score")
            ):
                functions.append(
                    dict(
                        function=function.name,
                        line=function.lineno,
                        observe_lines=observation_lines,
                        literal_strings=sorted(set(literals)),
                        note="inventory_not_a_dataflow_or_invariance_certificate",
                    )
                )
        inventory.append(
            dict(
                skill=file.parent.name, sha256=hashlib.sha256(data).hexdigest(), functions=functions
            )
        )
    file = args.source / "frozen_skills/stack_bowls_two_79dfa1/skills.py"
    namespace, _ = validate.load_skills(file.read_text("utf-8"))
    points = [[-0.25, 0.0, 0.76], [0.25, 0.0, 0.76]]
    bowl_outputs = []
    for permutation in itertools.permutations(range(2)):
        observation = dict(
            ok=True,
            table_z_estimate=0.741,
            roles={
                name: dict(position_world=points[index], fitted=True, rim_points=100)
                for name, index in zip(("bowl_a", "bowl_b"), permutation, strict=True)
            },
        )
        result = namespace["locate_bowls"](
            SimpleNamespace(observe=lambda observation=observation: copy.deepcopy(observation)), {}
        )
        bowl_outputs.append(dict(permutation=permutation, observation=observation, result=result))
    report = dict(
        scope="source_inventory_and_original_CPU_counterexample_no_automatic_proof",
        inventory=inventory,
        direct_category_or_clip_score_literals=[
            row["skill"]
            for row in inventory
            for function in row["functions"]
            if set(function["literal_strings"]) & {"category", "clip_score"}
        ],
        bowls_counterexample=bowl_outputs,
        bowls_same_geometry_different_plan=bowl_outputs[0]["result"]["plan"]
        != bowl_outputs[1]["result"]["plan"],
        limits=[
            "No observation-use analyzer implemented",
            "No robot or model invoked",
            "Syntactic absence of label literals is insufficient for invariance",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                skills=len(inventory),
                direct_label_literals=report["direct_category_or_clip_score_literals"],
                bowls_different_plan=report["bowls_same_geometry_different_plan"],
            )
        )
    )


if __name__ == "__main__":
    main()
