import math
import re

CONFIG = {
    "observation_ttl_s": 0.75,
    "minimum_confidence": 0.35,
    "confirmations": 2,
    "maximum_surface_change_m": 0.06,
    "pregrasp_height_m": 0.15,
    "handoff_xy_m": 0.055,
    "handoff_min_height_m": 0.035,
    "handoff_max_height_m": 0.24,
    "maximum_waypoint_distance_m": 0.08,
}


def _vector(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in value):
        return None
    if not all(math.isfinite(x) for x in value):
        return None
    return tuple(float(x) for x in value)


def _approach(surface, eef):
    pregrasp = (surface[0], surface[1], surface[2] + CONFIG["pregrasp_height_m"])
    delta = tuple(pregrasp[i] - eef[i] for i in range(3))
    distance = math.sqrt(sum(x * x for x in delta))
    scale = min(1.0, CONFIG["maximum_waypoint_distance_m"] / max(distance, 1e-12))
    waypoint = tuple(eef[i] + scale * delta[i] for i in range(3))
    relative = tuple(eef[i] - surface[i] for i in range(3))
    near = (
        math.hypot(relative[0], relative[1]) <= CONFIG["handoff_xy_m"]
        and CONFIG["handoff_min_height_m"] <= relative[2] <= CONFIG["handoff_max_height_m"]
    )
    return pregrasp, waypoint, near


def _measurement(observation):
    required = [
        "episode_id",
        "target_id",
        "frame_id",
        "captured_s",
        "now_s",
        "pixel_sha256",
        "camera",
    ]
    if any(observation.get(key) in (None, "") for key in required):
        return None, "missing_observation_identity"
    if not isinstance(observation["frame_id"], int) or isinstance(observation["frame_id"], bool):
        return None, "invalid_frame_id"
    if observation["frame_id"] < 0:
        return None, "invalid_frame_id"
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(observation["pixel_sha256"])):
        return None, "invalid_pixel_digest"
    if not isinstance(observation.get("visible"), bool) or not isinstance(
        observation.get("unique_target"), bool
    ):
        return None, "invalid_identity_flags"
    surface = _vector(observation.get("surface_world_m"))
    eef = _vector(observation.get("eef_world_m"))
    if surface is None or eef is None:
        return None, "missing_or_invalid_geometry"
    if any(
        isinstance(observation[key], bool)
        or not isinstance(observation[key], (int, float))
        or not math.isfinite(observation[key])
        for key in ["now_s", "captured_s"]
    ):
        return None, "invalid_observation_time"
    age = observation["now_s"] - observation["captured_s"]
    if not math.isfinite(age) or not 0 <= age <= CONFIG["observation_ttl_s"]:
        return None, "stale_or_future_observation"
    confidence = observation.get("confidence")
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
    ):
        return None, "invalid_confidence"
    if not observation.get("visible") or not observation.get("unique_target"):
        return None, "identity_not_observable"
    if confidence < CONFIG["minimum_confidence"] or confidence > 1:
        return None, "confidence_out_of_range"
    return (surface, eef), None


def ordinary(observation):
    """Unmonitored waypoint proposal; caller must supply one current measurement."""
    geometry = _measurement(observation)[0]
    if geometry is None:
        return {"decision": "unsupported", "reason": "unusable_current_measurement"}
    surface, eef = geometry
    pregrasp, waypoint, near = _approach(surface, eef)
    return {
        "decision": "handoff_ready" if near else "approach",
        "waypoint_world_m": list(waypoint),
        "pregrasp_world_m": list(pregrasp),
        "effect_check": "eef_in_pregrasp_region" if near else "await_next_observation",
        "execute": False,
    }


def full_refresh(observation, previous=None):
    """Recheck identity and geometry on every supplied observation."""
    measured, reason = _measurement(observation)
    if measured is None:
        return {"decision": "reobserve_or_stop", "reason": reason, "execute": False}
    if previous is None:
        return {
            "decision": "confirm_target",
            "reason": "second_fresh_frame_required",
            "execute": False,
        }
    if observation["episode_id"] != previous.get("episode_id"):
        return {"decision": "unsupported", "reason": "episode_changed", "execute": False}
    if observation["target_id"] != previous.get("target_id"):
        return {"decision": "unsupported", "reason": "target_changed", "execute": False}
    if observation["camera"] != previous.get("camera"):
        return {"decision": "reobserve_or_stop", "reason": "camera_changed", "execute": False}
    if observation["frame_id"] <= previous.get("frame_id", -1):
        return {"decision": "reobserve_or_stop", "reason": "frame_not_new", "execute": False}
    prior_surface = _vector(previous.get("surface_world_m"))
    if prior_surface is None:
        return {
            "decision": "reobserve_or_stop",
            "reason": "previous_geometry_unknown",
            "execute": False,
        }
    movement = math.dist(measured[0], prior_surface)
    if movement > CONFIG["maximum_surface_change_m"]:
        result = ordinary(observation)
        result.update(decision="replan_from_current_target", target_motion_m=movement)
        return result
    return ordinary(observation)


def dependency_triggered(observation, previous=None, invalidated_facts=()):
    """Check only motion-invalidated cached facts; pose remains current-frame gated."""
    allowed = {"target_identity", "target_pose", "pregrasp_region"}
    unknown = set(invalidated_facts) - allowed
    if unknown:
        return {"decision": "unsupported", "reason": "unknown_invalidation", "execute": False}
    if previous is None:
        invalidated = allowed
    else:
        invalidated = set(invalidated_facts)
        if observation.get("episode_id") != previous.get("episode_id"):
            return {"decision": "unsupported", "reason": "episode_changed", "execute": False}
        if observation.get("target_id") != previous.get("target_id"):
            return {"decision": "unsupported", "reason": "target_changed", "execute": False}
        if observation.get("camera") != previous.get("camera"):
            invalidated.update(allowed)
        if observation.get("frame_id", -1) <= previous.get("frame_id", -1):
            return {"decision": "reobserve_or_stop", "reason": "frame_not_new", "execute": False}
    if "target_identity" in invalidated and not observation.get("unique_target"):
        return {"decision": "unsupported", "reason": "target_identity_unknown", "execute": False}
    measured, reason = _measurement(observation)
    if measured is None:
        return {"decision": "reobserve_or_stop", "reason": reason, "execute": False}
    if previous is None:
        return {
            "decision": "confirm_target",
            "reason": "second_fresh_frame_required",
            "execute": False,
        }
    if "target_pose" in invalidated:
        prior_surface = _vector(previous.get("surface_world_m"))
        if prior_surface is None:
            return {
                "decision": "reobserve_or_stop",
                "reason": "previous_geometry_unknown",
                "execute": False,
            }
        movement = math.dist(measured[0], prior_surface)
        result = ordinary(observation)
        if movement > CONFIG["maximum_surface_change_m"]:
            result.update(decision="replan_from_current_target", target_motion_m=movement)
        return result
    if "pregrasp_region" in invalidated:
        measured, reason = _measurement(observation)
        if measured is None:
            return {"decision": "reobserve_or_stop", "reason": reason, "execute": False}
        return ordinary(observation)
    return {"decision": "retain_verified_facts", "invalidated": [], "execute": False}
