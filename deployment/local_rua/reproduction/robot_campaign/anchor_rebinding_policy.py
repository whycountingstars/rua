import math


def pot_position(observation):
    if not isinstance(observation, dict) or observation.get("ok") is not True:
        return None
    roles = observation.get("roles")
    if not isinstance(roles, dict):
        return None
    if len(roles) != 2:
        return None
    candidates, can_count = [], 0
    for component in roles.values():
        if not isinstance(component, dict) or isinstance(component.get("is_can"), bool):
            return None
        label = component.get("is_can")
        if label not in (0.0, 1.0):
            return None
        can_count += label == 1.0
        if component.get("found") != 1.0:
            return None
        count = component.get("point_count")
        position = component.get("position_world")
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or count < (30 if label == 0.0 else 40)
        ):
            return None
        if not isinstance(position, list) or len(position) != 3:
            return None
        if any(
            isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
            for x in position
        ):
            return None
        box = component.get("xyxy")
        if (
            not isinstance(box, list)
            or len(box) != 4
            or any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in box)
            or box[2] <= box[0]
            or box[3] <= box[1]
        ):
            return None
        if label == 0.0:
            candidates.append(position)
    return candidates[0] if len(candidates) == 1 and can_count == 1 else None


def rebind(info, before, after):
    previous, current = pot_position(before), pot_position(after)
    if previous is None or current is None:
        return None, {"status": "unknown", "reason": "pot_component_unresolved"}
    delta = [float(b - a) for a, b in zip(previous, current, strict=True)]
    if abs(delta[0]) > 0.1 or abs(delta[1]) > 0.1 or abs(delta[2]) > 0.025:
        return None, {"status": "unknown", "reason": "surface_delta_out_of_scope", "delta": delta}
    targets = [info.get("target_x"), info.get("target_y")]
    if any(
        isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
        for x in targets
    ):
        return None, {"status": "unknown", "reason": "original_target_invalid"}
    result = dict(info)
    result["target_y"] = round(targets[1] + delta[1], 4)
    return result, {"status": "measured", "delta": delta}
