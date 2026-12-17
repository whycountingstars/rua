PART_REGIONS = {
    "upper edge of screen": ("screen", "upper_edge"),
    "screen upper edge": ("screen", "upper_edge"),
    "lower edge of screen": ("screen", "lower_edge"),
    "screen lower edge": ("screen", "lower_edge"),
}


def build_visual_request(goal):
    kind = goal.get("target_kind", "object")
    if kind not in {"object", "part"}:
        raise ValueError("Unknown target kind")
    part = goal.get("part", "").strip()
    if (kind == "part") != bool(part):
        raise ValueError("Only part targets must specify a part")
    semantic_part, region = PART_REGIONS.get(part.casefold(), (part, None))
    required = ["parent_instance_identity", "visible_object_mask"]
    if kind == "part":
        required += ["part_mask", "part_belongs_to_parent"]
    if region:
        required += ["object_oriented_boundary"]
    if goal["relation"] in {"open", "closed", "on", "off"}:
        required += ["articulated_or_functional_state_measurement"]
    else:
        required += ["target_reference_relation"]
    return {
        "schema": "rua.visual_request.v1",
        "object_phrase": goal["target"],
        "parent_class_hint": goal["detector_class"],
        "target_kind": kind,
        "requested_part": part,
        "semantic_part": semantic_part,
        "geometric_region": region,
        "region_coordinate_frame": "object" if region else None,
        "appearance": goal["appearance"],
        "reference_phrase": goal["reference"],
        "reference_appearance": goal["reference_appearance"],
        "relation": goal["relation"],
        "required_evidence": required,
        "completion_cue": goal["completion_cue"],
        "desired_state_text": goal["assertion"],
        "assertion_is_evidence": False,
    }


def unavailable_part_result(goal):
    return {
        "status": "unknown",
        "reason": "part_detector_not_available",
        "route": "needs_part_visual_backend",
        "perception_request": build_visual_request(goal),
    }
