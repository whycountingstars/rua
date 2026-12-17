import argparse
import hashlib
import json
from pathlib import Path


def review(root):
    episodes = list(root.rglob("results/episodes.jsonl"))
    if len(episodes) != 1:
        raise ValueError("expected_one_episode_ledger")
    ledger = episodes[0]
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    details = []
    for row in rows:
        evidence = ledger.parent.parent / "evidence" / row["episode_id"] / "logiv_adapter"
        receipts = [
            json.loads(p.read_bytes()) for p in sorted(evidence.glob("model_calls/*.receipt.json"))
        ]
        if not receipts or any(not r.get("response_received") for r in receipts):
            raise ValueError("missing_complete_model_receipts")
        details.append(
            dict(
                seed=row["seed"],
                native_success=row["official_success"],
                infra_failure=row["infra_failure"],
                layout_sha256=row["layout_sha256"],
                model_calls=len(receipts),
                total_tokens=sum(r["usage"]["total_tokens"] for r in receipts),
                model_wait_seconds=sum(r["wait_seconds"] for r in receipts),
                remote_wall_seconds=row["remote_wall_seconds"],
                primitive_calls=row["primitive_calls"],
                termination=row.get("self_report"),
            )
        )
    return dict(
        ledger=str(ledger),
        ledger_sha256=hashlib.sha256(ledger.read_bytes()).hexdigest(),
        episodes=details,
        total={
            key: sum(r[key] for r in details)
            for key in [
                "model_calls",
                "total_tokens",
                "model_wait_seconds",
                "remote_wall_seconds",
                "primitive_calls",
            ]
        },
        native_success=sum(r["native_success"] is True for r in details),
        attempted=len(details),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = args.snapshot / "overnight_20261212"
    original = review(root / "logiv_v1")
    candidate = review(root / "logiv_evidence_v1")
    a = {r["seed"]: r for r in original["episodes"]}
    b = {r["seed"]: r for r in candidate["episodes"]}
    if set(a) != {100001, 100003} or set(a) != set(b):
        raise ValueError("case_set_mismatch")
    for seed in a:
        if a[seed]["layout_sha256"] != b[seed]["layout_sha256"]:
            raise ValueError("layout_mismatch")
        if a[seed]["infra_failure"] or b[seed]["infra_failure"]:
            raise ValueError("invalid_policy_comparison")
    result = dict(
        scope="two_development_layouts_shared_LOGIV_adapter",
        original=original,
        candidate=candidate,
        candidate_over_original={
            key: candidate["total"][key] / value for key, value in original["total"].items()
        },
        success_improvement=False,
        behavior_equivalence_claim=False,
        unknown_termination_is_not_task_success=True,
        unplayed_original_suffix_not_claimed_as_causal_counterfactual=True,
    )
    args.out.mkdir(exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
