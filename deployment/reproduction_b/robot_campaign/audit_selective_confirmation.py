import argparse
import contextlib
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch


def load_module(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--implementation", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    checks = []

    def check(name, value, detail=None):
        checks.append(dict(name=name, passed=bool(value), detail=detail))

    plan_path = args.delivery / "selective_confirmation_plan.json"
    plan = json.loads(plan_path.read_bytes())
    implementation = args.out / "implementation"
    implementation.mkdir()
    for name, expected in plan["implementation_sha256"].items():
        file = args.delivery / name
        if not file.exists():
            file = args.implementation / name
        data = file.read_bytes()
        check("frozen_source:" + name, hashlib.sha256(data).hexdigest() == expected)
        (implementation / name).write_bytes(data)
    check(
        "all_four_tasks_and_six_cases_remain", len(plan["tasks"]) == 4 and len(plan["seeds"]) == 6
    )
    check("reset_wrapper_not_released", plan["reset_wrapper_released"] is False)
    check(
        "all_resident_failure_preserved",
        plan["original_all_resident_plan_rejected_not_run"] is True,
    )
    baseline = args.out / "synthetic_baseline"
    save(baseline / "plan.json", dict(tasks=plan["tasks"], seeds=[701, 702]))
    for skill in plan["tasks"]:
        for seed in (701, 702):
            save(baseline / skill / f"campaign/splits/{seed}.json", dict(synthetic=True, seed=seed))
    runner = load_module("B_selective_runner", implementation / "selective_resident_experiment.py")
    execution = args.out / "synthetic_routing"
    commands = []

    def fake_run(command, **kwargs):
        commands.append(list(map(str, command)))
        if command[0] == "nvidia-smi":
            value = "0\n" if "--query-gpu=memory.used" in command else ""
            return subprocess.CompletedProcess(command, 0, stdout=value, stderr="")
        if "prepare" in command:
            work = Path(command[command.index("--work-root") + 1])
            (work / "campaign/splits").mkdir(parents=True)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    argv = [
        "audit",
        "--root",
        str(implementation),
        "--baseline",
        str(baseline),
        "--out",
        str(execution),
        "--uuid",
        "CPU_FIXTURE_NO_GPU",
        "--resident-skills",
        *plan["resident_skills"],
    ]
    with patch.object(sys, "argv", argv), patch.object(runner.subprocess, "run", fake_run):
        with (args.out / "synthetic_routing.log").open("w") as log, contextlib.redirect_stdout(log):
            runner.main()
    grouping = {}
    for file in execution.glob("*.json"):
        value = json.loads(file.read_bytes())
        if isinstance(value, dict) and "episodes" in value:
            treatment, rest = file.stem.split("_", 1)
            skill = rest.rsplit("_", 1)[0]
            grouping.setdefault(treatment + "/" + skill, []).append(len(value["episodes"]))
    for skill in plan["tasks"]:
        check("original_fresh:" + skill, sorted(grouping["original/" + skill]) == [1, 1])
        expected = [2] if skill in plan["resident_skills"] else [1, 1]
        check("candidate_frozen_mode:" + skill, sorted(grouping["candidate/" + skill]) == expected)
    for side in ("original", "candidate"):
        for skill in plan["tasks"]:
            for seed in (701, 702):
                relative = Path(skill) / f"campaign/splits/{seed}.json"
                check(
                    f"same_layout:{side}:{skill}:{seed}",
                    (baseline / relative).read_bytes()
                    == (execution / side / relative).read_bytes(),
                )
    gate_module = load_module(
        "B_selective_gate", implementation / "selective_confirmation_experiment.py"
    )
    review = args.delivery / "review.json"

    class BeforeExternalExecution(Exception):
        pass

    external = []

    def block(command, **kwargs):
        external.append(list(map(str, command)))
        raise BeforeExternalExecution

    gate_out = args.out / "gate_pass_no_execution"
    argv = [
        "audit",
        "--root",
        str(implementation),
        "--plan",
        str(plan_path),
        "--out",
        str(gate_out),
        "--uuid",
        "CPU_FIXTURE_NO_GPU",
        "--development-review",
        str(review),
    ]
    with patch.object(sys, "argv", argv), patch.object(gate_module.subprocess, "run", block):
        try:
            gate_module.main()
        except BeforeExternalExecution:
            pass
    gate = json.loads((gate_out / "development_gate.json").read_bytes())
    check(
        "gate_accepts_qualified_subset_before_first_external",
        len(external) == 1
        and external[0][2] == "prepare"
        and all(gate["decisions"][skill] for skill in plan["resident_skills"]),
        gate,
    )
    (implementation / "measured_entry.py").write_bytes(b"synthetic_invalid_source")
    invalid_out = args.out / "gate_reject_changed_source"
    argv[argv.index(str(gate_out))] = str(invalid_out)
    external.clear()
    error = None
    with patch.object(sys, "argv", argv), patch.object(gate_module.subprocess, "run", block):
        try:
            gate_module.main()
        except ValueError as exc:
            error = str(exc)
    check(
        "changed_source_rejected_before_external",
        error == "selective_confirmation_source_mismatch:measured_entry.py" and not external,
        error,
    )
    shutil.copyfile(args.implementation / "measured_entry.py", implementation / "measured_entry.py")
    report = dict(
        scope="CPU_fixture_original_runner_routing_and_pre_execution_gate_no_robot",
        plan_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        frozen_at=plan["frozen_at_shanghai"],
        checks=checks,
        all_checks_passed=all(row["passed"] for row in checks),
        synthetic_grouping=grouping,
        intercepted_commands=commands,
        limits=[
            "No 120xxx layout or outcome read",
            "External worker commands were intercepted",
            "Actual robot timing/success/equivalence remains unverified by this fixture",
        ],
    )
    save(args.out / "review.json", report)
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"])))


if __name__ == "__main__":
    main()
