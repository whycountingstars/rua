import argparse
import ast
import copy
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path
from types import SimpleNamespace


def components(kind, side=1, stand_kind=1):
    def base(position, **extra):
        return dict(point_count=200, position_world=position, xyxy=[1, 1, 12, 12], **extra)

    if kind == "can":
        return [
            base(
                [side * 0.28, 0.1, 0.798],
                is_can=1.0,
                found=1,
                score=0.01,
                radius=0.035,
                top_z=0.855,
            ),
            base([0.0, 0.0, 0.82], is_can=0.0, found=1),
        ]
    if kind == "phone":
        return [
            base([side * 0.24, -0.02, 0.75], kind=0, yaw=0.4, score=0.01),
            base([side * 0.1, 0.1, 0.88], kind=stand_kind, score=0.02),
        ]
    return [
        base([0.0, -0.12, 0.78], slot=0, found=1),
        base([-0.25, 0.0, 0.76], slot=1, found=1, ext_x=0.1, ext_y=0.03, clipped=0),
        base([0.25, 0.0, 0.76], slot=2, found=1, ext_x=0.05, ext_y=0.05, clipped=0),
    ]


def independent_admission(values, field, expected):
    if not isinstance(values, list) or len(values) != len(expected):
        return False
    observed = []
    for item in values:
        if not isinstance(item, dict):
            return False
        tag = item.get(field)
        if isinstance(tag, bool) or not isinstance(tag, (int, float)) or not math.isfinite(tag):
            return False
        point = item.get("position_world")
        if not isinstance(point, list) or len(point) != 3:
            return False
        if any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
            for v in point
        ):
            return False
        observed.append(tag)
    return sorted(observed) == expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--projection", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location(
        "B_original_validate", args.source / "runtime/validate.py"
    )
    validate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validate)
    candidate = None
    if args.projection:
        spec = importlib.util.spec_from_file_location("B_readonly_A_projection", args.projection)
        candidate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(candidate)
    cases = [
        ("can", "move_can_pot_d885e5", "locate_can", "is_can", [0, 1]),
        ("phone", "place_phone_stand_4161b3", "locate_objects", "kind", [0, 1]),
        ("phone", "place_phone_stand_4161b3", "locate_objects", "kind", [0, 2]),
        ("burger", "place_burger_fries_d3b046", "locate", "slot", [0, 1, 2]),
    ]
    equality, boundaries, source_audit, duplicates = [], [], [], []
    for kind, skill, function, field, expected in cases:
        source = (args.source / "frozen_skills" / skill / "skills.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        source_audit.append(
            dict(
                skill=skill,
                sha256=hashlib.sha256(source.encode()).hexdigest(),
                api_observe_functions=[
                    node.name
                    for node in tree.body
                    if isinstance(node, ast.FunctionDef)
                    and any(
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Attribute)
                        and isinstance(call.func.value, ast.Name)
                        and call.func.value.id == "api"
                        and call.func.attr == "observe"
                        for call in ast.walk(node)
                    )
                ],
                reads_category_or_clip_score=any(
                    isinstance(node, ast.Constant) and node.value in ("category", "clip_score")
                    for node in ast.walk(tree)
                ),
            )
        )

        def locate(values, order, labels, source=source, function=function):
            namespace, _ = validate.load_skills(source)
            observation = dict(
                ok=True,
                roles={
                    labels[i]: dict(
                        copy.deepcopy(values[index]),
                        category="untrusted-CLIP-label",
                        clip_score=0.001,
                    )
                    for i, index in enumerate(order)
                },
            )
            result = namespace[function](SimpleNamespace(observe=lambda: observation), {})
            return dict(output=result, cache=copy.deepcopy(namespace.get("CACHE")))

        for side in (-1, 1):
            values = components(kind, side, expected[-1] if kind == "phone" else 1)
            labels = [f"role_{i}" for i in range(len(values))]
            baseline = locate(values, tuple(range(len(values))), labels)
            for order in itertools.permutations(range(len(values))):
                for names in itertools.permutations(labels):
                    result = locate(values, order, names)
                    equality.append(
                        dict(
                            skill=skill,
                            side=side,
                            expected_tags=expected,
                            order=order,
                            labels=names,
                            output_and_cache_same=result == baseline,
                        )
                    )
            contract = dict(field=field, values=expected)
            invalid = []
            invalid.append(("missing_component", values[:-1]))
            duplicate = copy.deepcopy(values)
            duplicate[-1][field] = duplicate[0][field]
            invalid.append(("duplicate_tag", duplicate))
            missing = copy.deepcopy(values)
            missing[0].pop(field)
            invalid.append(("missing_tag", missing))
            for name, value in (
                ("nan_tag", float("nan")),
                ("bool_tag", True),
                ("str_tag", str(expected[0])),
            ):
                bad = copy.deepcopy(values)
                bad[0][field] = value
                invalid.append((name, bad))
            for coordinate in range(3):
                bad = copy.deepcopy(values)
                bad[0]["position_world"][coordinate] = float("nan")
                invalid.append((f"nan_position_{coordinate}", bad))
            for name, bad in invalid:
                expected_rejection = not independent_admission(bad, field, expected)
                actual = candidate.admitted(bad, contract) if candidate is not None else False
                boundaries.append(
                    dict(
                        skill=skill,
                        side=side,
                        name=name,
                        independent_rejects=expected_rejection,
                        A_admits=actual,
                        correct=expected_rejection and not actual,
                    )
                )
            if candidate is not None:
                boundaries.append(
                    dict(
                        skill=skill,
                        side=side,
                        name="valid_admitted",
                        correct=candidate.admitted(values, contract),
                    )
                )
            ambiguous = copy.deepcopy(values)
            ambiguous.append(copy.deepcopy(values[1 if kind == "burger" else 0]))
            ambiguous[-1]["position_world"][0] += 0.06
            names = [f"ambiguous_{i}" for i in range(len(ambiguous))]
            first = locate(ambiguous, tuple(range(len(ambiguous))), names)
            last = locate(ambiguous, tuple(reversed(range(len(ambiguous)))), names)
            duplicates.append(
                dict(
                    skill=skill,
                    side=side,
                    duplicate_tag=ambiguous[-1][field],
                    same_tag_order_changes_output_or_cache=first != last,
                    first=first,
                    reversed=last,
                    must_not_be_admitted=not independent_admission(ambiguous, field, expected),
                )
            )
    report = dict(
        scope="original_frozen_locator_role_permutation_equivalence_not_robot_success",
        source_audit=source_audit,
        permutation_checks=equality,
        permutations=len(equality),
        all_permutation_outputs_and_cache_equal=all(
            row["output_and_cache_same"] for row in equality
        ),
        boundary_checks=boundaries,
        all_boundaries_correct=all(row["correct"] for row in boundaries),
        duplicate_order_counterexamples=duplicates,
        A_projection_sha256=hashlib.sha256(args.projection.read_bytes()).hexdigest()
        if args.projection
        else None,
        limitations=[
            "Equivalence requires unique complete semantic tags; "
            "duplicate tags can be last-writer order dependent",
            "Geometry tags are detector hypotheses, not certified object identities",
            "This covers these frozen locator functions and CACHE only; "
            "real motion and wall time remain to be tested",
            "stack_bowls excluded because role-key ordering can choose "
            "different source and target bowls",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "permutations",
                    "all_permutation_outputs_and_cache_equal",
                    "all_boundaries_correct",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
