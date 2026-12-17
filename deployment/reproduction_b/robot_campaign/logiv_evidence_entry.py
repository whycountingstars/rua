import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import logiv_entry
from evidence_version_gate import candidate_runner

SCOPE = "matched_LOGIV_evidence_version_candidate_not_original"
FILES = (
    "compile_once_entry.py",
    "logiv_entry.py",
    "logiv_bridge.py",
    "evidence_version_gate.py",
    "logiv_evidence_entry.py",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(work, source):
    campaign = work / "campaign"
    if list((campaign / "results").glob("*")) or list((campaign / "evidence").glob("*")):
        raise ValueError("candidate_requires_new_empty_campaign_not_old_results")
    path = campaign / "campaign.json"
    config = json.loads(path.read_bytes())
    if config.get("reproduction_scope") != (
        "released_frozen_skill_F_new_robot_episodes_environment_repro_not_paper_score"
    ):
        raise ValueError("candidate_requires_original_fresh_preparation_not_prior_adaptation")
    shutil.copytree(campaign / "candidates/F", campaign / "candidates/LV")
    (campaign / "candidate_original_preparation.json").write_bytes(path.read_bytes())
    config.update(
        campaign_id="logiv_evidence_v1_" + config["campaign_id"],
        reproduction_scope=SCOPE,
        adapter_manifest=dict(
            files={name: digest(Path(__file__).parent / name) for name in FILES},
            official_logiv_files={
                file.relative_to(source).as_posix(): digest(file)
                for file in sorted(source.rglob("*"))
                if file.is_file() and "__pycache__" not in file.parts
            },
            differences=[
                "original_LOGIV_shared_executor_adaptation_capabilities_retained",
                "after_valid_null_reply_identical_full_request_same_action_epoch_stops",
                "termination_is_unresolved_not_task_success",
                "no_cached_answer_reused_no_unknown_promoted_to_true",
                "changed_request_or_physical_action_attempt_allows_query",
                "fixed_camera_no_new_active_viewpoint_capability",
                "no_budget_refund_or_original_result_mutation",
                "original_runtime_feedback_empty_scope_only",
            ],
            candidate="LV",
            robot_run_completed=False,
        ),
    )
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--logiv-source", type=Path, required=True)
    parser.add_argument("--stage-only", action="store_true")
    parser.add_argument("--clip-path", type=Path)
    parser.add_argument("--device-uuid")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--downward", type=Path)
    parser.add_argument("--val", type=Path)
    parser.add_argument("--model", default="gpt-4o")
    parser.add_argument("--key-env", default="OPENAI_API_KEY")
    parser.add_argument("--base-url-env", default="OPENAI_BASE_URL")
    parser.add_argument("--request-timeout", type=float, default=60.0)
    args = parser.parse_args()
    if args.stage_only:
        stage(args.work_root.resolve(), args.logiv_source.resolve())
        print(json.dumps(dict(staged=True, candidate="LV", model_or_robot_executed=False)))
        return
    for name in ["clip_path", "device_uuid", "seed", "downward", "val"]:
        if getattr(args, name) is None:
            raise ValueError("execution_argument_required:" + name)
    for path in [args.downward, args.val]:
        if not path.is_file():
            raise ValueError("planner_or_validator_missing:" + str(path))
    if not os.environ.get(args.key_env):
        raise ValueError("configured_api_key_environment_missing")
    config = json.loads((args.work_root / "campaign/campaign.json").read_bytes())
    if config.get("reproduction_scope") != SCOPE:
        raise ValueError("separate_candidate_staging_required_no_original_result_relabeling")
    manifest = config["adapter_manifest"]
    for name, expected in manifest["files"].items():
        if digest(Path(__file__).parent / name) != expected:
            raise ValueError("candidate_adapter_changed:" + name)
    for name, expected in manifest["official_logiv_files"].items():
        if digest(args.logiv_source / name) != expected:
            raise ValueError("original_LOGIV_source_changed:" + name)
    original = logiv_entry.run_with_api
    logiv_entry.run_with_api = candidate_runner(original)
    args.operation, args.candidate = "episode", "LV"
    args.episode_hook = lambda: logiv_entry.install(args)
    logiv_entry.worker(args)


if __name__ == "__main__":
    main()
