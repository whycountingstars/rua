import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan_file = args.snapshot / "selective_confirmation_v1/resident/plan.json"
    plan = json.loads(plan_file.read_bytes())
    audit = json.loads(args.audit.read_bytes())
    branch = "selective_confirmation_v1/resident/"
    rows, differences = [], []
    for case in plan["cases"]:
        skill, seed = case["skill"], case["seed"]
        arms = {}
        for arm in ("original", "candidate"):
            items = [
                x
                for x in audit["campaigns"].get(branch + arm + "/" + skill, [])
                if x["row"]["seed"] == seed
            ]
            arms[arm] = sorted(items, key=lambda x: x["row"]["started_at"])
        first = {name: values[0] if values else None for name, values in arms.items()}
        original, candidate = first["original"], first["candidate"]
        complete = original is not None and candidate is not None
        layout_equal = (
            original["row"]["layout_sha256"] == candidate["row"]["layout_sha256"]
            if complete
            else None
        )
        movements_equal = original["movements"] == candidate["movements"] if complete else None
        successful = (
            all(
                x["row"]["official_success"] is True and not x["row"]["infra_failure"]
                for x in first.values()
            )
            if complete
            else None
        )
        status = "preparation_unknown_retained" if not case["eligible"] else "not_yet_fully_paired"
        if complete:
            status = (
                "strict_equal_success"
                if layout_equal and movements_equal and successful
                else "strict_gate_failed"
            )
        if complete and not movements_equal:
            a, b = original["movements"], candidate["movements"]
            mismatch = next(
                (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y),
                min(len(a), len(b)),
            )
            differences.append(
                dict(
                    skill=skill,
                    seed=seed,
                    first_movement_index=mismatch,
                    original=a[mismatch] if mismatch < len(a) else None,
                    candidate=b[mismatch] if mismatch < len(b) else None,
                    observations_equal=original["observation_results"]
                    == candidate["observation_results"],
                )
            )
        rows.append(
            dict(
                skill=skill,
                seed=seed,
                eligible=case["eligible"],
                preparation_reason=case.get("reason"),
                status=status,
                layout_equal=layout_equal,
                movements_equal=movements_equal,
                both_native_success=successful,
                attempts={name: len(values) for name, values in arms.items()},
                first_attempt_rows={name: x["row"] if x else None for name, x in first.items()},
            )
        )
    summary = {}
    for skill in sorted({x["skill"] for x in rows}):
        cases = [x for x in rows if x["skill"] == skill]
        summary[skill] = dict(
            planned=len(cases),
            valid_layouts=sum(x["eligible"] for x in cases),
            preparation_unknown=sum(not x["eligible"] for x in cases),
            strict_equal_success=sum(x["status"] == "strict_equal_success" for x in cases),
            strict_failed=sum(x["status"] == "strict_gate_failed" for x in cases),
            pending=sum(x["status"] == "not_yet_fully_paired" for x in cases),
        )
    completed = all(x["status"] != "not_yet_fully_paired" for x in rows)
    result = dict(
        scope="all_24_frozen_selective_confirmation_cases_first_attempts_no_unknown_dropped",
        plan_sha256=hashlib.sha256(plan_file.read_bytes()).hexdigest(),
        summary=summary,
        rows=rows,
        first_movement_differences=differences,
        planned_denominator=len(rows),
        all_eligible_pairs_recorded=completed,
        strict_release_gate="FAIL"
        if any(x["status"] == "strict_gate_failed" for x in rows)
        else ("PASS_ON_VALID_LAYOUTS" if completed else "UNKNOWN"),
        native_success_never_implies_trace_equivalence=True,
        unknown_in_planned_denominator=True,
        limitation=(
            "Preparation failures remain unknown; no full-suite speed ratio on strict gate failure"
        ),
    )
    (args.out / "review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(dict(summary=summary, complete=completed, release=result["strict_release_gate"]))
    )


if __name__ == "__main__":
    main()
