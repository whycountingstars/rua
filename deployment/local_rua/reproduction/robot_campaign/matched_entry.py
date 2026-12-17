import argparse
import hashlib
import json
import math
import sys
from pathlib import Path


def append(path, value):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False) + "\n")


def placement_evidence(api, target_x, target_y):
    observation = api.observe()
    candidates = [
        value
        for value in observation.get("roles", {}).values()
        if value.get("is_can", 0) > 0.5 and value.get("found", 0) > 0.5
    ]
    if observation.get("ok") is not True or len(candidates) != 1:
        return {"state": "unknown", "reason": "identity_or_detection_missing"}
    can = candidates[0]
    position = can.get("position_world", [])
    try:
        valid = len(position) == 3 and all(math.isfinite(float(value)) for value in position)
        height, radius = float(can.get("height", 0)), float(can.get("radius", 0))
        valid = valid and math.isfinite(height) and math.isfinite(radius)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        return {"state": "unknown", "reason": "invalid_position"}
    if abs(height - 0.115) > 0.025 or not 0.028 <= radius <= 0.062:
        return {"state": "unknown", "reason": "shape_evidence_insufficient"}
    open_grippers = all(api.gripper_state(arm).get("open") is True for arm in ("left", "right"))
    error_x, error_y = abs(position[0] - target_x), abs(position[1] - target_y)
    return dict(
        state="pass" if error_x <= 0.025 and error_y <= 0.025 and open_grippers else "fail",
        x_error=error_x,
        y_error=error_y,
        grippers_open=open_grippers,
        scope="can_position_and_grippers_only_not_full_pose_or_stability",
        spawn_score=can.get("score"),
        position=position,
    )


def install(args):
    import validate

    original = validate.load_skills

    def load(source):
        namespace, atoms = original(source)
        frozen_fallback = namespace["fallback"]

        def fallback(api):
            log = Path(api._out) / "matched_policy.jsonl"
            initial = namespace["locate_can"](api, {})
            if "arm" not in initial:
                append(log, dict(kind="initial_detection_failed", result=initial))
                return frozen_fallback(api)
            target_x, target_y = initial["target_x"], initial["target_y"]
            for attempt in range(2):
                result = frozen_fallback(api)
                api.wait(0.2)
                evidence = placement_evidence(api, target_x, target_y)
                append(
                    log,
                    dict(kind="boundary_check", attempt=attempt, result=result, evidence=evidence),
                )
                if evidence["state"] == "pass":
                    return dict(
                        status="success",
                        failure_code=None,
                        partial_evidence=evidence,
                        full_success_source="unmodified_official_settle_and_check_success",
                    )
                if evidence["state"] == "unknown":
                    return dict(
                        status="failed",
                        failure_code="placement_evidence_unknown",
                        partial_evidence=evidence,
                    )
                if attempt == 0:
                    append(log, dict(kind="local_repair", subject="can", reason=evidence))
            return dict(status="failed", failure_code="placement_verification_failed")

        namespace["fallback"] = fallback
        return namespace, atoms

    validate.load_skills = load


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    config = json.loads((args.work_root / "campaign/campaign.json").read_bytes())
    if config.get("reproduction_scope") != "matched_RUA_position_verifier_prototype":
        raise ValueError("use_separate_staged_R_campaign")
    expected = config["matched_entry_sha256"]
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != expected:
        raise ValueError("matched_source_changed_after_staging")
    sys.path.insert(0, str(args.bridge.resolve()))
    from compile_once_entry import worker

    args.operation, args.candidate = "episode", "R"
    args.episode_hook = lambda: install(args)
    worker(args)


if __name__ == "__main__":
    main()
