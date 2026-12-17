import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main():
    source = Path(__file__).resolve().parent
    project = source.parents[3]
    out = project / "runs/A_robot_campaign_20261212_v1/can_projection_confirmation_delivery_v1"
    out.mkdir(exist_ok=False)
    text = (source / "confirmation_experiment.py").read_text("utf-8")
    begin = text.index('    for filename, directory in [("resident_experiment.py", "resident")]:')
    end = text.index("    if args.projection:", begin)
    text = text[:begin] + text[end:]
    text = text.replace('"resident_v1/" + skill', '"projection_v1/" + skill')
    text = text.replace('"confirmation_experiment.py"', '"can_projection_confirmation.py"')
    before = "    expected_sources = {"
    extra = (
        '    for filename, expected in plan["implementation_sha256"].items():\n'
        "        if hashlib.sha256((args.root / filename).read_bytes()).hexdigest() != expected:\n"
        '            raise ValueError("projection_confirmation_source_mismatch:" + filename)\n'
        "    if hashlib.sha256(args.development_review.read_bytes()).hexdigest() "
        '!= plan["development_review_sha256"]:\n'
        '        raise ValueError("projection_development_review_mismatch")\n'
    )
    if text.count(before) != 1:
        raise ValueError("unexpected_confirmation_source")
    text = text.replace(before, extra + before)
    filename = "can_projection_confirmation.py"
    (out / filename).write_text(text, encoding="utf-8")
    for action in ["format", "check"]:
        subprocess.run(
            [str(project / ".venv/Scripts/python.exe"), "-m", "ruff", action, str(out)],
            check=True,
        )
    review = project / "runs/A_robot_campaign_20261212_v1/analysis_snapshot_112729/review.json"
    plan = json.loads((source / "confirmation_plan.json").read_bytes())
    plan.update(
        scope="new_layout_can_only_frozen_geometry_projection_confirmation",
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        tasks=["move_can_pot_d885e5"],
        seeds=list(range(130001, 130007)),
        training=False,
        development_review_sha256=hashlib.sha256(review.read_bytes()).hexdigest(),
        unsupported_or_not_released_tasks={
            "place_phone_stand_4161b3": "development_fallback_no_demonstrated_skipping_gain",
            "place_burger_fries_d3b046": "development_movements_differ_original_2_of_3_success",
            "stack_bowls_two_79dfa1": "role_key_order_can_change_policy",
        },
        release_gate="completed successful strict development pairs for this can skill only",
        implementation_sha256={filename: hashlib.sha256((out / filename).read_bytes()).hexdigest()},
        resident_experiment_executed=False,
    )
    for name in [
        "measured_entry.py",
        "projection_entry.py",
        "projection_contracts.json",
        "projection_experiment.py",
    ]:
        plan["implementation_sha256"][name] = hashlib.sha256(
            (source / name).read_bytes()
        ).hexdigest()
    (out / "can_projection_confirmation_plan.json").write_text(
        json.dumps(plan, indent=2), encoding="utf-8"
    )
    (out / "projection_development_review_112729.json").write_bytes(review.read_bytes())
    print(json.dumps(dict(delivery=str(out), plan=plan)))


if __name__ == "__main__":
    main()
