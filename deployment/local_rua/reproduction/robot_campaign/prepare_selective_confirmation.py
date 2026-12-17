import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError("nonexact_source_transformation:" + before)
    return text.replace(before, after)


def main():
    source = Path(__file__).resolve().parent
    project = source.parents[3]
    output = project / "runs/A_robot_campaign_20261212_v1/selective_confirmation_delivery_v2"
    output.mkdir(exist_ok=False)
    runner = (source / "resident_experiment.py").read_text("utf-8")
    runner = replace_once(
        runner,
        "    args = parser.parse_args()",
        '    parser.add_argument("--resident-skills", nargs="+", required=True)\n'
        "    args = parser.parse_args()",
    )
    runner = replace_once(
        runner,
        "            cases=cases,",
        "            cases=cases,\n            resident_skills=args.resident_skills,",
    )
    runner = replace_once(
        runner,
        '["cold", "resident"] if task_index % 2 == 0 else ["resident", "cold"]',
        '["original", "candidate"] if task_index % 2 == 0 else ["candidate", "original"]',
    )
    runner = replace_once(
        runner,
        'if treatment == "cold" else [eligible]',
        'if treatment == "original" or skill not in args.resident_skills else [eligible]',
    )
    runner = runner.replace(
        '["cold_one_process_per_episode", "resident_one_process_per_task"]',
        '["original_fresh_process", "candidate_selective_resident_with_fresh_fallback"]',
    )
    runner = runner.replace(
        "task0_cold_first_task1_warm_first_alternating",
        "task0_original_first_task1_candidate_first_alternating",
    )
    (output / "selective_resident_experiment.py").write_text(runner, encoding="utf-8")
    confirmation = (source / "confirmation_experiment.py").read_text("utf-8")
    confirmation = confirmation.replace(
        '"confirmation_experiment.py"', '"selective_confirmation_experiment.py"'
    )
    confirmation = confirmation.replace(
        '"resident_experiment.py"', '"selective_resident_experiment.py"'
    )
    confirmation = replace_once(
        confirmation,
        "    expected_sources = {",
        '    for filename, expected in plan["implementation_sha256"].items():\n'
        "        if hashlib.sha256((args.root / filename).read_bytes()).hexdigest() != expected:\n"
        '            raise ValueError("selective_confirmation_source_mismatch:" + filename)\n'
        "    expected_sources = {",
    )
    confirmation = replace_once(
        confirmation,
        "    development = json.loads(args.development_review.read_bytes())",
        "    if hashlib.sha256(args.development_review.read_bytes()).hexdigest() "
        '!= plan["development_review_sha256"]:\n'
        '        raise ValueError("frozen_development_review_mismatch")\n'
        '    modes = plan["candidate_execution"]\n'
        '    if set(modes) != set(plan["tasks"]) or any(mode not in '
        '{"resident", "fresh_original_process"} for mode in modes.values()):\n'
        '        raise ValueError("invalid_frozen_execution_modes")\n'
        '    if set(plan["resident_skills"]) != '
        '{skill for skill, mode in modes.items() if mode == "resident"}:\n'
        '        raise ValueError("resident_list_mode_mismatch")\n'
        "    development = json.loads(args.development_review.read_bytes())",
    )
    confirmation = replace_once(
        confirmation,
        '    if not all(gate["decisions"].values()):',
        '    if not all(gate["decisions"][skill] for skill in plan["resident_skills"]):',
    )
    confirmation = replace_once(
        confirmation,
        "        decisions={},",
        '        candidate_execution=plan["candidate_execution"],\n        decisions={},',
    )
    confirmation = replace_once(
        confirmation,
        "                str(args.root / filename),",
        "                str(args.root / filename),\n"
        '                "--resident-skills",\n'
        '                *plan["resident_skills"],',
    )
    (output / "selective_confirmation_experiment.py").write_text(confirmation, encoding="utf-8")
    for action in ["format", "check"]:
        subprocess.run(
            [str(project / ".venv/Scripts/python.exe"), "-m", "ruff", action, str(output)],
            check=True,
        )
    parent = source / "confirmation_plan.json"
    plan = json.loads(parent.read_bytes())
    review = project / "runs/A_robot_campaign_20261212_v1/analysis_snapshot_111539/review.json"
    resident = ["move_can_pot_d885e5", "place_phone_stand_4161b3"]
    plan.update(
        scope="independent_new_layout_selective_process_reuse_with_frozen_fresh_fallback",
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        original_all_resident_plan_sha256=hashlib.sha256(parent.read_bytes()).hexdigest(),
        original_all_resident_plan_rejected_not_run=True,
        development_review_sha256=hashlib.sha256(review.read_bytes()).hexdigest(),
        resident_skills=resident,
        candidate_execution={
            skill: ("resident" if skill in resident else "fresh_original_process")
            for skill in plan["tasks"]
        },
        no_outcome_dependent_fallback=True,
        resident_treatments=["original_fresh_process", "candidate_fixed_selective_process_reuse"],
        release_gate=(
            "strict development success/action/return/step equality required "
            "for resident families; "
            "remaining families retain exact original fresh-process entry"
        ),
        reset_wrapper_released=False,
    )
    implementation = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in output.glob("*.py")
    }
    for name in [
        "measured_entry.py",
        "projection_entry.py",
        "projection_contracts.json",
        "projection_experiment.py",
    ]:
        implementation[name] = hashlib.sha256((source / name).read_bytes()).hexdigest()
    plan["implementation_sha256"] = implementation
    (output / "selective_confirmation_plan.json").write_text(
        json.dumps(plan, indent=2), encoding="utf-8"
    )
    (output / review.name).write_bytes(review.read_bytes())
    print(
        json.dumps(
            dict(
                delivery=str(output),
                frozen_at_shanghai=plan["frozen_at_shanghai"],
                implementation_sha256=implementation,
            )
        )
    )


if __name__ == "__main__":
    main()
