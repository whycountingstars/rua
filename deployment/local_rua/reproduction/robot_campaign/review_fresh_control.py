import argparse
import hashlib
import json
from pathlib import Path

from review_overnight import load_campaign, pairs


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.delivery / "manifest.json").read_bytes())
    root = args.snapshot / "overnight_20261212"
    work = root / "fresh_control_v1"
    resume = root / "fresh_resume_v1"
    original_commands = json.loads((work / "commands.json").read_bytes())
    resumed_commands = json.loads((resume / "commands.json").read_bytes())
    children = [x for x in original_commands if not x["label"].endswith("_prepare")]
    children += resumed_commands
    labels = [x["label"] for x in children]
    if len(labels) != len(set(labels)):
        raise ValueError("duplicate_policy_attempts")
    remote_delivery = args.snapshot / "fresh_control_delivery_v1"
    closure = {
        name: digest(args.snapshot / name) == expected == digest(args.delivery / name)
        for name, expected in plan["source_sha256"].items()
    }
    closure["manifest"] = digest(remote_delivery / "manifest.json") == digest(
        args.delivery / "manifest.json"
    )
    cases = []
    for case in plan["cases"]:
        rows = []
        for arm in plan["arms"]:
            campaign = work / arm / case["skill"] / "campaign"
            items = [x for x in load_campaign(campaign) if x["record"]["seed"] == case["seed"]]
            if len(items) != 1:
                raise ValueError("missing_or_duplicate_episode")
            if digest(campaign / "splits" / f"{case['seed']}.json") != case["layout_sha256"]:
                raise ValueError("layout_mismatch")
            rows.append(items)
        pair = pairs(*rows)[0]
        cases.append(dict(skill=case["skill"], seed=case["seed"], pair=pair))
    expected = {
        f"{arm}_{case['skill']}_{case['seed']}" for case in plan["cases"] for arm in plan["arms"]
    }
    if set(labels) != expected:
        raise ValueError("command_coverage_mismatch")
    report = dict(
        planned_pairs=len(plan["cases"]),
        policy_children=len(children),
        original_children=len(children) - len(resumed_commands),
        resumed_children=len(resumed_commands),
        original_finished_marker=(work / "finished.json").is_file(),
        resume_finished_marker=(resume / "finished.json").is_file(),
        source_closure=closure,
        selected_known_counterexamples=True,
        unbiased_drift_frequency=False,
        old_strict_gate_unchanged=True,
        exact_pairs=sum(x["pair"]["movements_exact_match"] for x in cases),
        native_successes=sum(
            x["pair"][key] is True
            for x in cases
            for key in ["original_success", "candidate_success"]
        ),
        cases=cases,
        commands=children,
    )
    if not all(closure.values()):
        raise ValueError("source_closure_failed")
    args.out.mkdir(exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in {"cases", "commands"}}))


if __name__ == "__main__":
    main()
