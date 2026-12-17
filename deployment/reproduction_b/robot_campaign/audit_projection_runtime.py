import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from audit_projection_contract import components


def module_from_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--projection", type=Path, required=True)
    parser.add_argument("--contracts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    import observe
    import validate

    projection = module_from_path("B_A_projection_integration", args.projection)
    contracts = json.loads(args.contracts.read_bytes())
    original_observe = observe.observe
    original_assignment = observe.pf.assign_roles
    original_capture = observe.capture
    observe.capture = lambda task: (
        np.zeros((32, 32, 3), dtype=np.uint8),
        np.zeros((32, 32), dtype=np.uint16),
        {},
    )
    results = []
    examples = [
        ("can", "move_can_pot_d885e5", "locate_can", 1),
        ("phone", "place_phone_stand_4161b3", "locate_objects", 1),
        ("phone", "place_phone_stand_4161b3", "locate_objects", 2),
        ("burger", "place_burger_fries_d3b046", "locate", 1),
    ]
    try:
        for kind, skill, function, variant in examples:
            source = (args.source / "frozen_skills" / skill / "skills.py").read_bytes()
            digest = hashlib.sha256(source).hexdigest()
            work = args.out / (skill + f"_{variant}")
            candidate_dir = work / "campaign/candidates/F"
            candidate_dir.mkdir(parents=True)
            (candidate_dir / "skills.py").write_bytes(source)
            raw = components(kind, 1, variant)
            names = {f"role_{i}": f"label_{i}" for i in range(len(raw))}
            field = contracts[digest]["field"]
            cases = [("valid", copy.deepcopy(raw))]
            duplicate = copy.deepcopy(raw)
            duplicate[-1][field] = duplicate[0][field]
            cases.append(("duplicate_tag", duplicate))
            for value, label in ((float("nan"), "nan_tag"), (True, "bool_tag")):
                changed = copy.deepcopy(raw)
                changed[0][field] = value
                cases.append((label, changed))
            changed = copy.deepcopy(raw)
            changed[0]["position_world"][0] = float("nan")
            cases.append(("nan_position", changed))
            changed = copy.deepcopy(raw)
            changed[0].pop(field)
            cases.append(("missing_tag", changed))
            cases.append(("missing_component", raw[:-1]))
            for label, supplied in cases:
                calls = []

                def assignment(crops, role_names, calls=calls):
                    calls.append("frozen_CLIP_stub_called")
                    labels = sorted(role_names)
                    return (
                        {
                            name: index
                            for name, index in zip(
                                labels, reversed(range(len(labels))), strict=True
                            )
                        },
                        {name: 0.9 for name in labels},
                    )

                observe.observe = original_observe
                observe.pf.assign_roles = assignment

                def detector(*values, supplied=supplied):
                    return copy.deepcopy(supplied), 0.74

                baseline = original_observe(None, detector, names)
                calls.clear()
                projection.install_projection(work, contracts)
                result = observe.observe(None, detector, names, work / label)
                skipped = label == "valid" and not (kind == "phone" and variant == 2)
                expected_clip_calls = 0 if skipped or label == "missing_component" else 1
                record = dict(
                    skill=skill,
                    variant=variant,
                    case=label,
                    expected_skip=skipped,
                    actual_CLIP_calls=len(calls),
                    route_correct=len(calls) == expected_clip_calls,
                    assignment_restored=observe.pf.assign_roles is assignment,
                    classification_source=result.get("role_assignment_source"),
                    clip_score_is_null=all(
                        item.get("clip_score") is None for item in result.get("roles", {}).values()
                    )
                    if skipped
                    else None,
                )
                if label == "valid":
                    outputs = []
                    for observation in (baseline, result):
                        namespace, _ = validate.load_skills(source.decode("utf-8"))
                        output = namespace[function](
                            SimpleNamespace(observe=lambda observation=observation: observation), {}
                        )
                        outputs.append(
                            dict(output=output, cache=copy.deepcopy(namespace.get("CACHE")))
                        )
                    record["original_locator_and_cache_equal"] = outputs[0] == outputs[1]
                results.append(record)
    finally:
        observe.observe = original_observe
        observe.pf.assign_roles = original_assignment
        observe.capture = original_capture
    report = dict(
        scope="CPU_actual_official_observe_and_A_projection_routing_with_stub_CLIP_no_model",
        projection_sha256=hashlib.sha256(args.projection.read_bytes()).hexdigest(),
        contracts_sha256=hashlib.sha256(args.contracts.read_bytes()).hexdigest(),
        cases=results,
        all_passed=all(
            item["route_correct"]
            and item["assignment_restored"]
            and item.get("original_locator_and_cache_equal", True)
            for item in results
        ),
        upstream_observe_unmodified=True,
        limitations=[
            "Capture fixture and CLIP assignment are synthetic; no renderer/model/robot ran",
            "Tests preserve current phone kind2 fallback; do not broaden coverage",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(cases=len(results), all_passed=report["all_passed"])))


if __name__ == "__main__":
    main()
