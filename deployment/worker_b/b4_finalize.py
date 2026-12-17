import argparse
import hashlib
import json
from pathlib import Path

from b4_reliability_audit import read_rows

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    audits = [ROOT / "runs" / f"B4_reliability_{split}_20261204"
              for split in ["test", "validation"]]
    checked = set()
    for folder in audits:
        evidence = json.loads((folder / "source_sha256.json").read_text())
        for name, expected in evidence.items():
            assert digest(Path(name)) == expected, name
            checked.add(name)
    source_audit = json.loads((ROOT / "runs/B4_probe_20261204/run_audit.json").read_text())
    for name in ["b4_inference.py", "b4_geometry.py", "b4_cuda.py"]:
        assert digest(ROOT / "deployment/worker_b" / name) == source_audit[name]["sha256"]
    plan_path = ROOT / "runs/B4_plan_20261204/plan.json"
    assert digest(plan_path) == source_audit["plan.json"]["sha256"]
    old = read_rows(
        ROOT / "runs/A_reliability_20261203_r2_remote/validation_epoch24_detections.jsonl"
    )
    new = read_rows(ROOT / "runs/B4_validation_scales_20261204_final/predictions.jsonl")
    old_lookup = {r["frame_id"]: r for r in old}
    new_full = [r for r in new if r["condition"] == "full640"]
    old_details = json.loads((audits[1] / "details.json").read_text())
    new_details = json.loads((ROOT / "runs/B4_scales_evaluation_20261204/details.json").read_text())
    old_scored = {(r["frame_id"], r["target"]): r for r in old_details if r["visible_pixels"]}
    decisions = [r for r in new_details if r["condition"] == "full640" and r["pixels"]]
    assert len(decisions) == len(old_scored) == 892
    same_decisions = sum(
        (r["hit"], r["refused"]) == (
            old_scored[r["frame_id"], r["target"]]["hit"],
            old_scored[r["frame_id"], r["target"]]["refused"])
        for r in decisions
    )
    assert same_decisions == 892
    exact = sum(r["detections"] == old_lookup[r["frame_id"]]["detections"] for r in new_full)
    results = dict(
        checked_immutable_source_files=len(checked),
        remote_inference_source_and_plan_sha_match=True,
        full640_decisions_matching_original=same_decisions,
        full640_exact_detection_lists_matching_original=exact,
        full640_frames=len(new_full),
        model_requests=len(new),
        model_calls=sum(r["model_calls"] for r in new),
        measured_request_wall_s=sum(r["latency_s"] for r in new),
        known_model_token_usage="Not an autoregressive token model; no planner/4B requests",
        resource_evidence_conflict=(
            "Startup stdout reported nonzero UUID; saved gpu_selection and cuda_binding "
            "reported zero UUID; complete reported visible_devices=0. Actual PCI B2 was "
            "saved. Preserve conflict; do not claim effective UUID binding."
        ),
        limitation="Source hashes audited after run, not a signed execution attestation",
    )
    args.out.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
