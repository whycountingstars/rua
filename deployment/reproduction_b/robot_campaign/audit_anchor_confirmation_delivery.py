import argparse
import collections
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--development", type=Path, required=True)
    parser.add_argument("--development-review", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.delivery / "manifest.json").read_bytes())
    parent = json.loads((args.development / "manifest.json").read_bytes())
    checks, runs = [], []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    for name, expected in plan["files_sha256"].items():
        check("frozen_source:" + name, sha(args.delivery / name) == expected)
        if name in parent["files_sha256"]:
            check("unchanged_development_source:" + name, sha(args.development / name) == expected)
    check(
        "parent_manifest_bound",
        sha(args.development / "manifest.json") == plan["parent_manifest_sha256"],
    )
    review = json.loads(args.development_review.read_bytes())
    check(
        "successful_development_review_bound",
        sha(args.development_review) == plan["successful_development_review_sha256"]
        and review["complete"]
        and review["all_initial_frozen_gates_passed"]
        and review["all_later_scope_diagnostics_passed"],
    )
    cases = plan["cases"]
    expected_cells = {(seed, name) for seed in plan["seeds"] for name in plan["offset_names"]}
    check(
        "exact_18_seed_offset_cells_54_arms",
        len(cases) == 18
        and {(row["seed"], row["offset_name"]) for row in cases} == expected_cells
        and all(sorted(row["order"]) == sorted(plan["arms"]) for row in cases)
        and sum(len(row["order"]) for row in cases) == plan["planned_policy_episodes"] == 54,
    )
    offset_map = dict(zip(plan["offset_names"], plan["offsets_y"], strict=True))
    check(
        "named_offsets_match_numeric",
        all(row["offset_y"] == offset_map[row["offset_name"]] for row in cases),
    )
    for name in plan["offset_names"]:
        for index in range(3):
            counts = collections.Counter(
                row["order"][index] for row in cases if row["offset_name"] == name
            )
            check(f"order_balance:{name}:{index}", counts == dict.fromkeys(plan["arms"], 2))
    check(
        "new_confirmation_xz_gate_frozen",
        plan["apparatus_additional_scope_gate"]
        == {"pot_uncommanded_x_max_m": 0.003, "pot_uncommanded_z_max_m": 0.003},
    )
    spec = importlib.util.spec_from_file_location(
        "b_exact_anchor_confirmation", args.delivery / "anchor_confirmation_experiment.py"
    )
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    for scenario in (
        "normal",
        "invalid_layout",
        "prepare_failure",
        "child_failure",
        "child_timeout",
        "gpu_busy",
    ):
        with tempfile.TemporaryDirectory(prefix="B_anchor_schedule_") as temporary:
            root = Path(temporary)
            frozen = root / "delivery"
            frozen.mkdir()
            synthetic = copy.deepcopy(plan)
            seed_map = {seed: 990001 + i for i, seed in enumerate(plan["seeds"])}
            synthetic["seeds"] = list(seed_map.values())
            for row in synthetic["cases"]:
                row["seed"] = seed_map[row["seed"]]
            (frozen / "manifest.json").write_text(json.dumps(synthetic), encoding="utf-8")
            for name in synthetic["files_sha256"]:
                (frozen / name).write_bytes((args.delivery / name).read_bytes())
            out = root / "output"
            observed = []
            failed_child = False

            def mock_run(command, scenario=scenario, observed=observed, **kwargs):
                nonlocal failed_child
                observed.append(command)
                if command[0] == "nvidia-smi":
                    memory = "999" if scenario == "gpu_busy" else "1"
                    return SimpleNamespace(
                        returncode=0, stdout=memory if "-i" in command else "", stderr=""
                    )
                if "prepare" in command:
                    work = Path(command[command.index("--work-root") + 1])
                    (work / "campaign/splits").mkdir(parents=True)
                    failed = (
                        scenario == "prepare_failure"
                        and work.name == "observe_control"
                        and work.parent.name == "zero"
                    )
                    return SimpleNamespace(returncode=int(failed))
                if "--operation" in command:
                    seed = int(command[command.index("--seed") + 1])
                    if not (scenario == "invalid_layout" and seed == 990003):
                        work = Path(command[command.index("--work-root") + 1])
                        (work / f"campaign/splits/{seed}.json").write_text(
                            json.dumps(dict(synthetic_seed=seed)), encoding="utf-8"
                        )
                    return SimpleNamespace(
                        returncode=int(scenario == "invalid_layout" and seed == 990003)
                    )
                if not failed_child and scenario in ("child_failure", "child_timeout"):
                    failed_child = True
                    if scenario == "child_timeout":
                        raise subprocess.TimeoutExpired(command, 600)
                    return SimpleNamespace(returncode=17)
                return SimpleNamespace(returncode=0)

            runner.subprocess = SimpleNamespace(
                run=mock_run, TimeoutExpired=subprocess.TimeoutExpired, STDOUT=subprocess.STDOUT
            )
            saved_argv = sys.argv
            sys.argv = [
                "audit_fixture",
                "--root",
                str(root),
                "--delivery",
                str(frozen),
                "--out",
                str(out),
                "--uuid",
                "GPU-SYNTHETIC",
            ]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    try:
                        runner.main()
                    except RuntimeError as error:
                        failure = str(error)
                    else:
                        failure = None
            finally:
                sys.argv = saved_argv
            if scenario == "gpu_busy":
                check(
                    "busy_gpu_rejected_before_materialization",
                    failure == "anchor_confirmation_gpu_not_free_before_trial"
                    and not any("--operation" in command for command in observed),
                )
                runs.append(dict(scenario=scenario, expected_refusal=failure))
                continue
            scheduled = json.loads((out / "scheduled_coverage.json").read_bytes())
            commands = json.loads((out / "commands.json").read_bytes())
            policy_commands = [row for row in commands if "--arm" in row["command"]]
            unknown = [row for row in scheduled if row["policy_attempted"] is False]
            expected_unknown = (
                9 if scenario == "invalid_layout" else 6 if scenario == "prepare_failure" else 0
            )
            check(
                scenario + ":all_54_rows_retained",
                len(scheduled) == 54
                and len(unknown) == expected_unknown
                and len(policy_commands) == 54 - expected_unknown,
            )
            check(
                scenario + ":six_materializations_no_replacements",
                sum("--operation" in row["command"] for row in commands) == 6,
            )
            check(
                scenario + ":arms_offsets_route_exactly",
                all(
                    row["command"][row["command"].index("--arm") + 1] in synthetic["arms"]
                    and float(row["command"][row["command"].index("--offset-y") + 1])
                    in synthetic["offsets_y"]
                    for row in policy_commands
                ),
            )
            valid_seeds = [
                seed
                for seed in synthetic["seeds"]
                if not (scenario == "invalid_layout" and seed == 990003)
            ]
            check(
                scenario + ":same_layout_bytes_all_available_cells",
                all(
                    (out / name / arm / f"campaign/splits/{seed}.json").read_bytes()
                    == (out / f"reference/campaign/splits/{seed}.json").read_bytes()
                    for name in synthetic["offset_names"]
                    for arm in synthetic["arms"]
                    for seed in valid_seeds
                    if not (
                        scenario == "prepare_failure"
                        and name == "zero"
                        and arm == "observe_control"
                    )
                ),
            )
            if scenario in ("child_failure", "child_timeout"):
                expected_code = 124 if scenario == "child_timeout" else 17
                check(
                    scenario + ":failed_first_attempt_retained_no_retry",
                    sum(row.get("child_returncode") == expected_code for row in scheduled) == 1
                    and len(policy_commands) == 54,
                )
            runs.append(
                dict(
                    scenario=scenario,
                    scheduled=len(scheduled),
                    attempted=len(policy_commands),
                    unknown=len(unknown),
                    failed_children=[
                        row["returncode"] for row in policy_commands if row["returncode"]
                    ],
                )
            )
    report = dict(
        scope="frozen_confirmation_source_and_synthetic_scheduler_no_actual_layouts_or_GPU",
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        scenarios=runs,
        manifest_sha256=sha(args.delivery / "manifest.json"),
        limitations=[
            "Synthetic seeds 990001-990006 only; no actual 160xxx layout read or executed",
            "Prior exact four-source CPU checks cover arm numerical isolation separately",
            "Parent review is SHA-bound metadata; runner does not reexecute sensor gate",
            "Inherited planned_probes=6 is development metadata; confirmation denominator is 54",
            "finished marker records scheduling, never task success",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"], scenarios=runs)))
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
