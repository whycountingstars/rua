"""Keep planner-visible evidence below transport clipping; full records stay in the audit."""
from __future__ import annotations

import json
from typing import Any

# Native Codex tool output clips at approximately 12k characters. Leave room
# for the action output when the same tool reply also embeds an observation.
PARENT_RECEIPT_CHARS = 8_000


def compact_size(value: Any) -> int:
    return len(json.dumps(value, separators=(",", ":"), ensure_ascii=False, default=str))


def compact_receipt(payload: dict[str, Any], limit: int = PARENT_RECEIPT_CHARS) -> dict[str, Any]:
    """Retain observed state and selected numeric facts before optional details."""
    first = ("status", "frame_step", "observed_state", "environment_terminated", "route_status", "travel", "grounded_report")
    out = {key: payload[key] for key in first if key in payload}
    out.update({key: value for key, value in payload.items() if key not in out})
    if "numeric_evidence" in out:
        numbers = []
        for raw in out["numeric_evidence"]:
            row = {k: v for k, v in raw.items() if k not in {"meaning", "mask_artifact"}}
            if "requested_labels" in row:
                row["requested_labels"] = [label[:100] for label in row["requested_labels"][-2:]]
            if "plane_fit" in row:
                row["plane_fit"] = {k: v for k, v in row["plane_fit"].items() if k != "meaning"}
            numbers.append(row)
        out["numeric_evidence"] = numbers
    if "scene_evidence" in out:
        scenes = []
        for raw in out["scene_evidence"]:
            row = {k: v for k, v in raw.items() if k != "identity_check"}
            for tag in ("current", "before"):
                if tag not in row:
                    continue
                frame = {k: v for k, v in row[tag].items() if k != "mask_artifact"}
                if frame.get("pixel_rows") and frame.get("pixel_cols"):
                    frame.pop("box", None)
                if "appearance_evidence" in frame:
                    frame["appearance_evidence"] = {k: v for k, v in frame["appearance_evidence"].items() if k != "meaning"}
                row[tag] = frame
            scenes.append(row)
        out["scene_evidence"] = scenes
    omitted = dict(out.get("omitted_evidence", {}))
    # Trim whole entries, never cut a guide sentence, JSON field or numeric value.
    # Keep the first guide passage until other optional scene detail is removed.
    for field, minimum in (("partial_outputs", 0), ("python_outputs", 0), ("overlapping_descriptions", 0),
                           ("guide_excerpts", 1), ("scene_evidence", 0), ("guide_excerpts", 0), ("numeric_evidence", 0)):
        values = list(out.get(field, []))
        while len(values) > minimum and compact_size(out) > limit - 280:
            values.pop()
            out[field] = values
            omitted[field] = omitted.get(field, 0) + 1
    if omitted:
        out["omitted_evidence"] = omitted
    if omitted.get("numeric_evidence") and "numeric_coverage" in out:
        step = out["numeric_coverage"]["scene_step"]
        values = out.get("numeric_evidence", [])
        out["numeric_coverage"] = {"scene_step": step, "samples_at_scene_step": sum(row["step"] == step for row in values),
                                   "other_sample_steps": sorted({row["step"] for row in values if row["step"] != step})}
        if "evidence_preview" in out:
            out["evidence_preview"] = {"meaning": "E1, E2, ... follow the original row order. Only the leading panels have numerical rows in this compact reply."}
    return out
