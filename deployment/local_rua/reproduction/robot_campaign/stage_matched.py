import argparse
import hashlib
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    args = parser.parse_args()
    campaign = args.work_root.resolve() / "campaign"
    if list((campaign / "results").glob("*")) or list((campaign / "evidence").glob("*")):
        raise ValueError("requires_new_campaign_before_any_episodes")
    path = campaign / "campaign.json"
    config = json.loads(path.read_bytes())
    if config["task"] != "move_can_pot":
        raise ValueError("position_verifier_only_supports_move_can_pot")
    shutil.copytree(campaign / "candidates/F", campaign / "candidates/R")
    (campaign / "campaign_original_preparation.json").write_bytes(path.read_bytes())
    config["campaign_id"] = "RUA_matched_" + config["campaign_id"]
    config["reproduction_scope"] = "matched_RUA_position_verifier_prototype"
    config["matched_entry_sha256"] = hashlib.sha256(
        (Path(__file__).parent / "matched_entry.py").read_bytes()
    ).hexdigest()
    config["limitations"] = [
        "Single-object negative control, not long-horizon evidence.",
        "Position and open-gripper evidence does not certify full pose, identity or stability.",
        "Same frozen detector and primitives; extra observations count toward budget.",
        "Original official success after settle remains the only task score.",
        "All future test results must be reported; no improvement is assumed.",
    ]
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(dict(staged=True, candidate="R", robot_run=False)))


if __name__ == "__main__":
    main()
