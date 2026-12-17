import argparse
import hashlib
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--logiv-source", type=Path, required=True)
    args = parser.parse_args()
    campaign = args.work_root.resolve() / "campaign"
    if list((campaign / "results").glob("*")) or list((campaign / "evidence").glob("*")):
        raise ValueError("stage_requires_fresh_prepared_campaign_do_not_relabel_old_results")
    path = campaign / "campaign.json"
    config = json.loads(path.read_bytes())
    shutil.copytree(campaign / "candidates/F", campaign / "candidates/L")
    (campaign / "campaign_original_preparation.json").write_bytes(path.read_bytes())
    config["campaign_id"] = "logiv_matched_" + config["campaign_id"]
    config["reproduction_scope"] = "matched_adaptation_LOGIV_reconstructed_core"
    config["adapter_manifest"] = {
        "files": {
            file.name: hashlib.sha256(file.read_bytes()).hexdigest()
            for file in (
                Path(__file__).parent / name
                for name in ("compile_once_entry.py", "logiv_entry.py", "logiv_bridge.py")
            )
        },
        "official_logiv_files": {
            str(file.relative_to(args.logiv_source)): hashlib.sha256(file.read_bytes()).hexdigest()
            for file in sorted(args.logiv_source.rglob("*"))
            if file.is_file() and "__pycache__" not in file.parts
        },
        "differences": [
            "reconstructed_example_task_not_original_experimental_config",
            "CompileOnce_frozen_primitives_replace_paper_VLA_WAM",
            "explicit_lift_then_original_place_lift_again",
            "pot_repair_unsupported_unless_shared_executor_is_extended_for_all_arms",
            "observation_API_charged_to_same_90_primitive_budget",
            "gpt4o_cost_and_wait_recorded_separately_in_logiv_adapter/model_calls",
            "API_wait_in_original_wall_budget_no_pause",
            "separate_L_candidate_never_count_as_original_F",
        ],
        "robot_run_completed": False,
    }
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"staged": True, "robot_run": False, "candidate": "L"}))


if __name__ == "__main__":
    main()
