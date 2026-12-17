import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def freeze(root, data, out):
    sources = [
        ("new_test", data / "test_plan.json", data / "test_scoring.json", "strict"),
        ("new_challenge", data / "challenge_plan.json", data / "challenge_scoring.json", "strict"),
        (
            "historical_synthetic",
            root / "A_entity_20261204_package10_data_v2/test_plan.json",
            root / "A_entity_20261204_package10_data_v2/test_scoring.json",
            "strict",
        ),
        (
            "historical_benchmark",
            root / "A_entity_20261204_package10_bench/plan.json",
            root / "A_entity_20261204_package10_bench/scoring.json",
            "benchmark",
        ),
        (
            "historical_entities",
            root / "A_entity_20261204_package10_regression/plan.json",
            root / "A_entity_20261204_package10_regression/scoring.json",
            "regression",
        ),
    ]
    jobs, labels, provenance = [], [], []
    for group, plan, scoring, profile in sources:
        inputs, expected = read(plan), read(scoring)
        assert {r["packet_id"] for r in inputs["jobs"]} == {r["packet_id"] for r in expected}
        jobs.extend(inputs["jobs"])
        labels.extend(dict(row, evaluation_group=group, score_profile=profile) for row in expected)
        provenance.append(
            dict(
                group=group,
                plan=str(plan),
                scoring=str(scoring),
                plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
                scoring_sha256=hashlib.sha256(scoring.read_bytes()).hexdigest(),
                count=len(expected),
                profile=profile,
            )
        )
    assert len({row["packet_id"] for row in jobs}) == len(jobs) == 253
    out.mkdir(exist_ok=False)
    plan = dict(
        schema="rua.entities.package11.eval.v1",
        jobs=jobs,
        comparison_conditions=["prior", "candidate"],
        scope="Text entity roles only; no visual or control authorization",
    )
    for name, value in [
        ("plan.json", plan),
        ("scoring.json", labels),
        ("provenance.json", provenance),
    ]:
        (out / name).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(dict(jobs=len(jobs), groups={r["group"]: r["count"] for r in provenance})))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    freeze(args.runs, args.data, args.out)


if __name__ == "__main__":
    main()
