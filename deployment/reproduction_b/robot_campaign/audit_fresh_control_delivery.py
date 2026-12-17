import argparse
import ast
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--layouts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest_path = args.delivery / "manifest.json"
    plan = json.loads(manifest_path.read_bytes())
    checks = []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    check("delivery_manifest_readable", manifest_path.is_file())
    for name, expected in plan["source_sha256"].items():
        path = args.source_root / name
        check("source_sha_available:" + name, path.is_file())
        if path.is_file():
            check("source_sha:" + name, sha(path) == expected)
    runner = args.delivery / "fresh_control_experiment.py"
    check("runner_sha", sha(runner) == plan["runner_sha256"])
    ast.parse(runner.read_text(encoding="utf-8"), feature_version=(3, 10))
    source = runner.read_text(encoding="utf-8")
    check(
        "no_candidate_or_state_reuse_tokens",
        not any(
            token in source
            for token in ("projection", "resident", "capture_reuse", "reset_seed", "retry")
        ),
    )
    check(
        "fixed_diagnostic_scope",
        plan["scope"].endswith("not_unseen_benchmark")
        and plan["planned_policy_episodes"] == 12
        and plan["arms"] == ["fresh_a", "fresh_b"],
    )
    check(
        "no_postselection",
        plan["no_postselection_or_retries"] is True
        and plan["does_not_retroactively_pass_failed_strict_gates"] is True,
    )
    check(
        "case_count_and_unique_pairs",
        len(plan["cases"]) == 6
        and len({(row["skill"], row["seed"]) for row in plan["cases"]}) == 6
        and all(
            row["order"] in (["fresh_a", "fresh_b"], ["fresh_b", "fresh_a"])
            for row in plan["cases"]
        ),
    )
    for row in plan["cases"]:
        path = args.layouts / row["source_layout"]
        check(
            f"layout_sha:{row['skill']}:{row['seed']}",
            path.is_file() and sha(path) == row["layout_sha256"],
        )
    report = dict(
        scope="matched_same_source_fresh_fresh_diagnostic_source_and_layout_audit",
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        plan=plan,
        limitations=[
            "No GPU or child process run",
            "Manifest binds remote measured and compile bytes; local copies unavailable",
            "Selected known drift cases are not an unbiased drift frequency estimate",
            "Exactness diagnostic cannot repair or relax prior strict gate",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"])))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
