import json
from copy import deepcopy

from pyrualean.arms import ArmResult
from pyrualean.handoff import compact_receipt


def test_oversized_receipt_preserves_actual_state_and_only_whole_citations():
    state = {"step": 7, "eef_pos": [.1, -.2, .72], "gripper_opening": .032}
    citations = [{"source": f"guide{i}.md", "start_line": 1, "end_line": 10, "text": "full applicable passage " * 45} for i in range(8)]
    rows = [{"sample_id": f"sample{i}", "step": 7, "valid_pixels": 40, "source_sample_id": f"s{i}",
             "axis_quantiles_xyz_m": {"p50": [.1, .2, .7]}, "meaning": "Repeated limitation " * 80} for i in range(6)]
    full = {"status":"observation_returned", "scene_evidence":[{"query":"surface", "identity_check":"advisory "*150,
             "current":{"step":7,"sample_id":"s0","found":True,"box":[1,2,3,4],"pixel_rows":[2,4],"pixel_cols":[1,3]}}],
            "numeric_evidence":rows,"guide_excerpts":citations,"observed_state":state,
            "grounded_report":{"unknowns":["Hidden base cannot be observed."]}}
    original = deepcopy(full)
    compact = compact_receipt(full)
    text = ArmResult(compact, compact=True).content_blocks[0]["text"]
    assert len(text) <= 8_000 and "[truncated]" not in text
    wire = json.loads(text)
    assert list(wire)[:2] == ["status", "observed_state"]
    assert wire["observed_state"] == state and wire["grounded_report"] == full["grounded_report"]
    assert [r["axis_quantiles_xyz_m"] for r in wire["numeric_evidence"]] == [r["axis_quantiles_xyz_m"] for r in rows]
    assert wire["guide_excerpts"] and all(g in citations for g in wire["guide_excerpts"])
    assert wire["omitted_evidence"]["guide_excerpts"] == len(citations)-len(wire["guide_excerpts"])
    assert full == original
