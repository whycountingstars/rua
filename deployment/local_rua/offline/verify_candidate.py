import json
import time
from pathlib import Path

from deployment.local_rua.skills_candidates.visual_pregrasp.policy import (
    dependency_triggered,
    full_refresh,
    ordinary,
)

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "runs/B_local_rua_package1/cpu_verification.json"


def observation(**updates):
    row = {
        "episode_id": "synthetic-layout-a",
        "target_id": "caller-resolved-target",
        "frame_id": 1,
        "captured_s": 10.0,
        "now_s": 10.2,
        "camera": "agentview",
        "pixel_sha256": "a" * 64,
        "surface_world_m": [0.1, -0.2, 0.08],
        "eef_world_m": [0.0, -0.2, 0.3],
        "confidence": 0.8,
        "visible": True,
        "unique_target": True,
    }
    row.update(updates)
    return row


def run():
    started = time.perf_counter()
    base = observation()
    shifted = observation(frame_id=2, surface_world_m=[0.32, -0.12, 0.08])
    ambiguous = observation(frame_id=2, unique_target=False)
    stale = observation(now_s=11.0)
    old_frame = observation(frame_id=1)
    changed_target = observation(frame_id=2, target_id="different-target")
    invalid_digest = observation(pixel_sha256="not-a-digest")
    invalid_flags = observation(visible="true")
    invalid_geometry = observation(eef_world_m=[0.0, float("nan"), 0.3])
    previous = base

    ordinary_result = ordinary(base)
    full_first = full_refresh(base)
    event_first = dependency_triggered(base)
    full_shift = full_refresh(shifted, previous)
    event_shift = dependency_triggered(shifted, previous, ["target_pose", "pregrasp_region"])
    full_ambiguous = full_refresh(ambiguous, previous)
    event_ambiguous = dependency_triggered(ambiguous, previous, ["target_identity"])
    full_stale = full_refresh(stale, previous)
    event_target = dependency_triggered(changed_target, previous, [])
    full_old = full_refresh(old_frame, previous)
    bad_digest = full_refresh(invalid_digest)
    bad_flags = full_refresh(invalid_flags)
    bad_geometry = full_refresh(invalid_geometry)

    assert ordinary_result["decision"] == "approach"
    assert ordinary_result["execute"] is False
    assert full_first["decision"] == event_first["decision"] == "confirm_target"
    assert full_shift["decision"] == "replan_from_current_target"
    assert event_shift["decision"] == "replan_from_current_target"
    assert event_shift["waypoint_world_m"] == full_shift["waypoint_world_m"]
    assert full_ambiguous["decision"] == "reobserve_or_stop"
    assert event_ambiguous["decision"] == "unsupported"
    assert full_stale["decision"] == "reobserve_or_stop"
    assert event_target["decision"] == "unsupported"
    assert full_old["reason"] == "frame_not_new"
    assert bad_digest["reason"] == "invalid_pixel_digest"
    assert bad_flags["reason"] == "invalid_identity_flags"
    assert bad_geometry["reason"] == "missing_or_invalid_geometry"

    moved_layout = observation(surface_world_m=[0.55, 0.17, 0.11], eef_world_m=[0.1, 0.1, 0.31])
    moved_result = ordinary(moved_layout)
    expected = [0.55, 0.17, 0.26]
    assert all(
        abs(a - b) < 1e-9 for a, b in zip(moved_result["pregrasp_world_m"], expected, strict=True)
    )

    checks = {
        "cases": 13,
        "ordinary_waypoint_uses_observed_target_and_ends_before_contact": True,
        "new_layout_coordinates_follow_input_observation": True,
        "target_shift_replans_from_current_pose": True,
        "guarded_versions_require_two_fresh_frames": True,
        "ambiguous_or_stale_observation_never_yields_action": True,
        "old_frame_rejected": True,
        "target_identity_change_unsupported": True,
        "invalid_digest_flags_and_geometry_rejected": True,
        "model_calls": 0,
        "cpu_wall_s": time.perf_counter() - started,
        "simulation_runs": 0,
        "robot_actions": 0,
        "scope": "Pure CPU synthetic policy checks, not model/robot qualification",
    }
    return checks


if __name__ == "__main__":
    result = run()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
