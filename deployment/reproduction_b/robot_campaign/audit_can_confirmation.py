import argparse
import contextlib
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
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
    plan_path = args.delivery / "can_projection_confirmation_plan.json"
    plan = json.loads(plan_path.read_bytes())
    root = args.out / "implementation"
    root.mkdir()
    checks = []

    def check(name, passed, detail=None):
        checks.append(dict(name=name, passed=bool(passed), detail=detail))

    for name, expected in plan["implementation_sha256"].items():
        source = args.delivery / name
        if not source.exists():
            source = args.implementation / name
        data = source.read_bytes()
        check("source:" + name, hashlib.sha256(data).hexdigest() == expected)
        (root / name).write_bytes(data)
    (root / "resident_experiment.py").write_bytes(
        (args.implementation / "resident_experiment.py").read_bytes()
    )
    check(
        "one_task_six_frozen_seeds",
        plan["tasks"] == ["move_can_pot_d885e5"] and plan["seeds"] == list(range(130001, 130007)),
    )
    check(
        "no_resident_training_replacement",
        not plan["training"]
        and not plan["resident_experiment_executed"]
        and plan["no_replacement_for_rejected_layouts"],
    )
    module = load(root / "can_projection_confirmation.py", "B_can_confirmation_gate")
    external = []

    class Intercepted(Exception):
        pass

    def block(command, **kwargs):
        external.append(list(map(str, command)))
        raise Intercepted

    output = args.out / "gate"
    argv = [
        "audit",
        "--root",
        str(root),
        "--plan",
        str(plan_path),
        "--out",
        str(output),
        "--uuid",
        "CPU_FIXTURE",
        "--projection",
        "--development-review",
        str(args.delivery / "projection_development_review_112729.json"),
    ]
    with patch.object(sys, "argv", argv), patch.object(module.subprocess, "run", block):
        try:
            module.main()
        except Intercepted:
            pass
    gate = json.loads((output / "development_gate.json").read_bytes())
    check(
        "qualified_gate_before_first_prepare",
        len(external) == 1 and "prepare" in external[0] and all(gate["decisions"].values()),
        gate,
    )
    original = (root / "measured_entry.py").read_bytes()
    (root / "measured_entry.py").write_bytes(b"synthetic_source_change")
    argv[argv.index(str(output))] = str(args.out / "changed_source")
    external.clear()
    error = None
    with patch.object(sys, "argv", argv), patch.object(module.subprocess, "run", block):
        try:
            module.main()
        except ValueError as exc:
            error = str(exc)
    check(
        "changed_source_blocks_external",
        not external and error == "projection_confirmation_source_mismatch:measured_entry.py",
        error,
    )
    (root / "measured_entry.py").write_bytes(original)
    baseline = args.out / "synthetic_baseline"
    save(baseline / "plan.json", dict(tasks=plan["tasks"], seeds=[701, 702, 703]))
    skill = plan["tasks"][0]
    for seed in [701, 702]:
        save(baseline / skill / f"campaign/splits/{seed}.json", dict(seed=seed, synthetic=True))
    runner = load(root / "projection_experiment.py", "B_can_projection_runner")
    commands = []

    def fake(command, **kwargs):
        commands.append(list(map(str, command)))
        if command[0] == "nvidia-smi":
            return subprocess.CompletedProcess(
                command, 0, stdout="0\n" if "--query-gpu=memory.used" in command else "", stderr=""
            )
        if "prepare" in command:
            work = Path(command[command.index("--work-root") + 1])
            (work / "campaign/splits").mkdir(parents=True)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    execution = args.out / "routing"
    argv = [
        "audit",
        "--root",
        str(root),
        "--baseline",
        str(baseline),
        "--out",
        str(execution),
        "--uuid",
        "CPU_FIXTURE",
    ]
    with patch.object(sys, "argv", argv), patch.object(runner.subprocess, "run", fake):
        with (args.out / "routing.log").open("w") as handle, contextlib.redirect_stdout(handle):
            runner.main()
    actual = json.loads((execution / "plan.json").read_bytes())
    workers = [
        cmd
        for cmd in commands
        if any(Path(arg).name in {"measured_entry.py", "projection_entry.py"} for arg in cmd)
    ]
    check(
        "only_can_four_fresh_workers",
        len(workers) == 4
        and all(not any("resident_experiment.py" in arg for arg in cmd) for cmd in commands),
    )
    for side in ["original", "projection"]:
        for seed in [701, 702]:
            relative = Path(skill) / f"campaign/splits/{seed}.json"
            check(
                f"layout:{side}:{seed}",
                (baseline / relative).read_bytes() == (execution / side / relative).read_bytes(),
            )
    check(
        "invalid_planned_seed_retained",
        any(
            row["skill"] == skill and row["seed"] == 703 and not row["valid_layout"]
            for row in actual["cases"]
        ),
    )
    declared_tasks = {row["skill"] for row in actual["cases"]}
    findings = []
    if declared_tasks != set(plan["tasks"]):
        findings.append(
            dict(
                kind="bookkeeping_scope_mismatch",
                expected_tasks=plan["tasks"],
                actual_tasks=sorted(declared_tasks),
                impact="Extra unsupported tasks have invalid-layout rows; no extra workers",
            )
        )
    if actual.get("development_only"):
        findings.append(
            dict(kind="confirmation_labeled_development", impact="Metadata labeling only")
        )
    report = dict(
        scope="CPU_source_gate_and_synthetic701_703_routing_no_robot_or_130xxx_data",
        frozen_at=plan["frozen_at_shanghai"],
        checks=checks,
        all_checks_passed=all(row["passed"] for row in checks),
        findings=findings,
        actual_synthetic_cases=actual["cases"],
        commands=commands,
    )
    save(args.out / "review.json", report)
    print(
        json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"], findings=findings))
    )


if __name__ == "__main__":
    main()
