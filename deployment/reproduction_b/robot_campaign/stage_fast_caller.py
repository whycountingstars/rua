import argparse
import hashlib
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    args = parser.parse_args()
    campaign = args.work_root / "campaign"
    if list((campaign / "results").iterdir()) or list((campaign / "evidence").iterdir()):
        raise ValueError("fresh_preparation_required_do_not_relabel_results")
    shutil.copytree(campaign / "candidates/F", campaign / "candidates/S")
    path = campaign / "campaign.json"
    config = json.loads(path.read_bytes())
    config["campaign_id"] = "Fast4B_shared_" + config["campaign_id"]
    config["reproduction_scope"] = "FastRUA4B_shared_executor_adaptation"
    config["caller_source_hashes"] = {
        name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
        for name in ("compile_once_entry.py", "fast_caller_entry.py")
    }
    config["caller_differences"] = [
        "Exact_new_Fast4B_weights_not_old_PyRUA",
        "Released_frozen_SKILL_manual_and_same_geometry_observations_plus_current_RGB",
        "Original_episode_orchestrated_loop_and_decision_validation_unchanged",
        "Synchronous_local_service_provider_replaces_filesystem_broker_transport_only",
        "Original_execution_wall_pauses_during_decisions_complete_wall_and_all_model_wait_reported",
        "New_execute_plan_tool_schema_not_original_FastRUA_python_cell_harness",
        "Shared_CompileOnce_frozen_executor_not_paper_end_to_end_FastRUA",
    ]
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(json.dumps(dict(prepared=True, candidate="S", model_run=False)))


if __name__ == "__main__":
    main()
