import argparse
import hashlib
import json
from pathlib import Path

from accounting import paired_acceptance, summarize_attempts


def read_episode(folder):
    report = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    attempts = [
        json.loads(line)
        for line in (folder / "token_ledger.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    report["accounting"] = summarize_attempts(attempts)
    report["run"] = str(folder)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.run / "plan.json").read_text(encoding="utf-8"))
    baseline, candidate, conditions = [], [], []
    for task in plan["tasks"]:
        for seed in plan["seeds"]:
            left = read_episode(args.run / f"baseline_t{task}_s{seed}")
            right = read_episode(args.run / f"candidate_t{task}_s{seed}")
            baseline.append(left)
            candidate.append(right)
            source_hashes = json.loads(
                (Path(right["run"]) / "source/manifest.json").read_text(encoding="utf-8")
            )
            if any(source_hashes.get(k) != v for k, v in plan["sources_sha256"].items()):
                raise ValueError("Candidate source differs from fixed experiment plan")
            result = paired_acceptance([left], [right], plan["ratio_target"])
            conditions.append(dict(task=task, seed=seed, **result))
    report = dict(
        schema="rua.efficiency.paired.report.v1",
        plan_sha256=hashlib.sha256((args.run / "plan.json").read_bytes()).hexdigest(),
        acceptance=paired_acceptance(baseline, candidate, plan["ratio_target"]),
        per_pair=conditions,
        baseline=[
            {
                k: r.get(k)
                for k in (
                    "run",
                    "status",
                    "environment_success",
                    "env_steps",
                    "accounting",
                    "internal_retry_audit_complete",
                )
            }
            for r in baseline
        ],
        candidate=[
            {
                k: r.get(k)
                for k in (
                    "run",
                    "status",
                    "environment_success",
                    "env_steps",
                    "accounting",
                    "internal_retry_audit_complete",
                )
            }
            for r in candidate
        ],
        limitations=plan["limitations"],
        worker_model_calls=0,
        training_or_model_improvement_demonstrated=False,
        scope="Fixed two-task smoke; no general success-rate estimate or 4B benefit attribution",
    )
    with args.out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report["acceptance"], indent=2))


if __name__ == "__main__":
    main()
