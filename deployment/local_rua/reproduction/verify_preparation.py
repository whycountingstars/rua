import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    package = args.package
    protocol = json.loads((package / "comparison_protocol.json").read_text("utf-8"))
    panel = json.loads((package / "task_panel.json").read_text("utf-8"))
    hashes = json.loads((package / "source_hashes.json").read_text("utf-8"))
    source = Path(__file__).with_name("prepare_comparison.py")
    checks = {
        "seven_unique_task_candidates": len(panel)
        == len({(row["suite"], row["task"]) for row in panel})
        == 7,
        "all_static_inputs_available": all(
            row["status"] == "static_inputs_available" for row in panel
        ),
        "all_source_hashes_unchanged": all(
            sha(ROOT / name) == digest for name, digest in hashes.items()
        ),
        "running_source_equals_snapshot": source.read_bytes()
        == (package / "prepare_source.py").read_bytes(),
        "readiness_remains_explicit": protocol["runner_enabled"] is False,
        "official_and_adapted_tracks_separate": protocol["tracks"]
        == ["original_implementation_reproduction", "matched_adaptation"],
        "capability_gaps_retained": all(row["missing_visual_capabilities"] for row in panel),
        "no_new_policy_or_visual_results_claimed": all(
            not row["new_policy_episode_executed"] and not row["full_visual_verifier_ready"]
            for row in panel
        ),
        "layout_and_runtime_checks_not_fabricated": all(
            not row["actual_initial_predicates_checked"]
            and not row["actual_layout_diversity_checked"]
            and not row["actual_new_scene_rendered"]
            for row in panel
        ),
        "candidate_not_counted_as_baseline": len(protocol["arms"])
        == protocol["pilot_budget_example"]["baseline_arms"]
        == 4,
    }
    logs = {}
    files = [source, Path(__file__)]
    for path in files:
        ast.parse(path.read_text("utf-8"))
    for action in [["check"], ["format", "--check"]]:
        result = subprocess.run(
            [sys.executable, "-m", "ruff", *action, *map(str, files)],
            capture_output=True,
            text=True,
            check=False,
        )
        label = " ".join(action)
        logs[label] = dict(returncode=result.returncode, output=result.stdout + result.stderr)
        checks[label] = result.returncode == 0
    document = ROOT / "docs/research/A/local_rua/reproduction-plan-20261211.zh-CN.md"
    links = re.findall(r"\]\(([^)]+)\)", document.read_text("utf-8"))
    missing = [
        link
        for link in links
        if not re.match(r"https?://|#", link)
        and not (document.parent / link.split("#")[0]).exists()
    ]
    checks["work_package_links_exist"] = not missing
    output = dict(
        scope="static_artifact_verification_only_not_simulation_or_reproduction_results",
        checks=checks,
        ruff=logs,
        missing_links=missing,
        input_files_hashed=len(hashes),
        source_sha256={path.name: sha(path) for path in files},
        passed=all(checks.values()),
    )
    (package / "verification.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (package / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    print(json.dumps(output, ensure_ascii=False), flush=True)
    if not output["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
