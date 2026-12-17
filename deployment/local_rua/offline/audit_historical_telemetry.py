import hashlib
import json
import statistics
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
HYBRID = ROOT / "runs/A_hybrid_20261204_paired_v1"
SEMANTIC = ROOT / "runs/B9_entities_coder_20261204_r1/predictions.jsonl"
OUT = ROOT / "runs/B_local_rua_audit_20261208/telemetry_audit.json"


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quantiles(values):
    if not values:
        return None
    ordered = sorted(values)
    return {
        "count": len(values),
        "p50": statistics.median(ordered),
        "p95_nearest_rank": ordered[max(0, (95 * len(ordered) + 99) // 100 - 1)],
        "min": ordered[0],
        "max": ordered[-1],
    }


def inspect_episode(name):
    run = HYBRID / name
    predictions = read_jsonl(run / "perceptions.jsonl")
    decisions = read_jsonl(run / "decisions.jsonl")
    chunks = read_jsonl(run / "vla_calls.jsonl")
    receipts = read_jsonl(run / "agent_receipts.jsonl")
    actions = read_jsonl(run / "actions.jsonl")
    result = json.loads((run / "result.json").read_text(encoding="utf-8"))
    source = run / "source/run_episode.py"
    simulation_source = run / "source/simulation.py"
    source_text = source.read_text(encoding="utf-8")
    simulation_text = simulation_source.read_text(encoding="utf-8")

    image_matches = []
    frame_steps = {}
    for row in predictions:
        step = int(row["frame_id"].rsplit("_", 1)[1])
        frame_steps[row["frame_id"]] = step
        image = run / "images" / f"{step:06}.png"
        pixels = Image.open(image).convert("RGB").tobytes()
        actual = hashlib.sha256(pixels).hexdigest()
        image_matches.append(actual == row["pixel_sha256"] == row["original_pixel_sha256"])

    decisions_by_step = {row["frame_id"]: row for row in decisions}
    joined = [
        dict(
            frame_id=frame,
            perception_step=step,
            decision_present=step in decisions_by_step,
            pixel_hash_in_decision="pixel_sha256" in decisions_by_step.get(step, {}),
            eef_in_decision="eef_world_m" in decisions_by_step.get(step, {}),
        )
        for frame, step in frame_steps.items()
    ]
    detections = [d for row in predictions for d in row.get("detections", [])]
    confidence = [float(d["confidence"]) for d in detections]
    inference = [float(row["model_pipeline_s"]) for row in predictions]
    capture_to_ready = [float(row["ready_s"] - row["captured_s"]) for row in predictions]
    decision_age = [float(row["observation_age_s"]) for row in decisions]
    handoff = next((row for row in decisions if row.get("request_vla")), None)
    receipt = receipts[0] if receipts else None
    handoff_delay = (
        receipt["started_s"] - handoff["event_created_s"]
        if receipt and handoff and receipt.get("started_s") and handoff.get("event_created_s")
        else None
    )

    return {
        "source_run_sha256": digest(run / "plan.json"),
        "code_sha256": digest(source),
        "simulation_code_sha256": digest(simulation_source),
        "native_success_after_episode": bool(result.get("environment_success")),
        "perception_calls": result.get("perception_calls"),
        "vla_calls": result.get("vla_calls"),
        "counts": {
            "perception_requests": len(predictions),
            "perception_sources": sorted({row.get("source") for row in predictions}),
            "decision_rows": len(decisions),
            "vla_chunks": len(chunks),
            "agent_receipts": len(receipts),
            "action_state_rows": len(actions),
        },
        "pixel_frame_binding": {
            "saved_rgb_raw_sha_matches_prediction": sum(image_matches),
            "total": len(image_matches),
            "all_match": all(image_matches),
            "decision_join_by_episode_and_frame_suffix": sum(r["decision_present"] for r in joined),
            "decisions_total": len(decisions),
            "decision_rows_have_pixel_digest": sum(r["pixel_hash_in_decision"] for r in joined),
            "decision_rows_have_eef_pose": sum(r["eef_in_decision"] for r in joined),
        },
        "perception_outputs": {
            "prediction_keys": sorted({k for row in predictions for k in row}),
            "detection_keys": sorted(
                {k for row in predictions for d in row.get("detections", []) for k in d}
            ),
            "confidence_descriptive_only": quantiles(confidence),
            "calibration_evidence_or_probability_semantics": False,
            "model_pipeline_s": quantiles(inference),
            "captured_to_ready_s": quantiles(capture_to_ready),
            "decision_observation_age_s": quantiles(decision_age),
            "frame_clock_source_declared_in_rows": any(
                "clock" in key for row in predictions for key in row
            ),
            "runtime_uses_monotonic_clock": "time.monotonic()" in simulation_text
            and "time.monotonic()" in source_text,
        },
        "vla_trace": {
            "chunk_keys": sorted({k for row in chunks for k in row}),
            "raw_action_array_or_model_text_logged": any(
                key in row for row in chunks for key in ["actions", "raw", "response"]
            ),
            "action_chunk_shape_only": all("predicted_shape" in row for row in chunks),
            "executed_action_arrays_in_separate_action_rows": sum(
                row.get("owner") == "vla" and isinstance(row.get("action"), list) for row in actions
            ),
            "chunk_observation_sha_present": all("observation_sha256" in row for row in chunks),
            "handoff_to_dispatch_start_s": handoff_delay,
            "synchronous_dispatcher_from_source": "dispatcher.handle(decision, router)"
            in source_text,
            "receipt_elapsed_s": receipt.get("elapsed_s") if receipt else None,
            "rpc_s_sum": sum(float(row.get("rpc_s", 0)) for row in chunks),
            "action_s_sum": sum(float(row.get("action_s", 0)) for row in chunks),
            "queue_enqueue_dequeue_or_cancel_fields": sorted(
                {
                    k
                    for row in chunks
                    for k in row
                    if any(x in k for x in ["queue", "cancel", "enqueue"])
                }
            ),
            "native_success_used_by_episode_wrapper_for_termination": (
                "simulation.success" in source_text
                and "self.env.check_success()" in simulation_text
            ),
            "native_success_logged_in_separate_action_rows": any(
                "native_success" in row for row in actions
            ),
            "decision_rows_contain_native_success": any(
                "native_success" in row for row in decisions
            ),
        },
    }


def inspect_semantic_outputs():
    rows = read_jsonl(SEMANTIC)
    raw_fields = set()
    parsed_fields = set()
    valid_json = 0
    for row in rows:
        try:
            parsed = json.loads(row["raw"])
            valid_json += 1
            if isinstance(parsed, dict):
                parsed_fields.update(parsed)
        except (KeyError, json.JSONDecodeError):
            pass
        raw_fields.update(row)
    return {
        "source_sha256": digest(SEMANTIC),
        "historical_development_outputs": len(rows),
        "record_fields": sorted(raw_fields),
        "parsed_json_rows": valid_json,
        "parsed_output_fields": sorted(parsed_fields),
        "all_rows_have_body_sha256": all("body_sha256" in row for row in rows),
        "all_rows_have_raw_response": all("raw" in row for row in rows),
        "all_rows_have_usage_and_latency": all(
            "usage" in row and "latency_s" in row for row in rows
        ),
        "all_rows_have_model_or_adapter_sha": all(
            any(k in row for k in ["model_sha256", "adapter_sha256"]) for row in rows
        ),
        "all_rows_have_prompt_body": all("body" in row or "messages" in row for row in rows),
        "rows_with_explicit_confidence_or_uncertainty": sum(
            any(k in row for k in ["confidence", "uncertainty", "probability"]) for row in rows
        ),
        "parsed_output_has_action_reference_constraints": all(
            k in parsed_fields for k in ["action", "reference", "constraints"]
        ),
        "calibration_assessed": False,
        "scoring_or_hidden_evaluation_labels_read": False,
    }


def main():
    aggregate = json.loads((HYBRID / "plan.json").read_text(encoding="utf-8"))
    historical_run_args = json.loads(
        (HYBRID / "hybrid_t0_s0/plan.json").read_text(encoding="utf-8")
    )["args"]
    report = {
        "scope": (
            "Read-only old development telemetry schema audit; no scoring files, "
            "model calls, or simulation"
        ),
        "hidden_evaluation_labels_read": False,
        "hybrid_aggregate_plan_sha256": digest(HYBRID / "plan.json"),
        "historical_topology": {
            "control_input_declaration": aggregate.get("control_inputs"),
            "vision_checkpoint_sha256": aggregate.get("onnx_sha256"),
            "vla_endpoint_configured_at_run_time": "http://127.0.0.1:18929",
            "locator_endpoint_configured_at_run_time": "http://127.0.0.1:18847",
            "onnx_local_path_configured": historical_run_args.get("onnx"),
            "locator_implementation_observed": "local_onnx_cpu",
            "coder4b_calls": aggregate.get("coder4b_calls"),
            "planner_model_calls": aggregate.get("planner_model_calls"),
        },
        "hybrid_development_episodes": {
            name: inspect_episode(name) for name in ["hybrid_t0_s0", "hybrid_t3_s0"]
        },
        "semantic_development_outputs": inspect_semantic_outputs(),
        "calibration_conclusion": (
            "ONNX detection confidence is logged as a raw detector score. The inspected runtime "
            "has a fixed threshold but no fitted calibration object or reliability record. The "
            "4B semantic JSON contains no confidence/uncertainty output. Calibration is unknown, "
            "not assumed and not measured against labels in this audit."
        ),
        "declaration_vs_implementation": (
            "Although the saved plan declares truth_for_control=false, run_episode.py reads "
            "simulation.success to stop its loops and gate chunk execution; "
            "simulation.step derives that value from env.check_success(). Treat native success "
            "as a privileged wrapper termination signal in these historical episodes, not "
            "evidence of an unprivileged policy."
        ),
        "predictability_from_legal_executor_features": {
            "deterministic_handoff_decision": (
                "The source rule is deterministic given target detection, current RGB-D surface "
                "geometry, EEF pose, frame age, and thresholds, but stored decision rows omit EEF, "
                "pixel digest, and camera. Recomputing the decision requires source replay plus "
                "other logs; the logged reason alone is not a predictor. The historical rule also "
                "depends on CLI target and objects_dict gating."
            ),
            "whether_next_vla_request_will_finish_task": (
                "Not supported: two development episodes are insufficient and request-time VLA "
                "observations cannot be recovered from hashes alone. Executed per-step VLA actions "
                "are present in actions.jsonl, but predicted chunk arrays/raw responses and "
                "discarded actions are absent from vla_calls.jsonl."
            ),
            "text_entity_targets": (
                "Raw semantic target strings are available for historical development calls, but "
                "no confidence, reference, action constraints, frame, or calibrated uncertainty "
                "is emitted."
            ),
            "queue_delay_or_cancellation": (
                "Not reconstructible from these logs; dispatch is synchronous and no queue "
                "enqueue/dequeue/cancel timestamps or command snapshots are recorded."
            ),
        },
        "field_gaps": [
            (
                "Perception predictions bind raw RGB SHA, frame suffix, capture/ready times, "
                "detections, and checkpoint; decisions omit pixel SHA, camera, and EEF pose. "
                "A join can be derived from episode prefix and numeric step suffix, but the "
                "decision row is not self-contained."
            ),
            (
                "VLA chunks log request id, observation SHA, RPC/action duration, shape, "
                "executed/discarded counts, and post-chunk native success. Executed per-step "
                "action arrays appear in actions.jsonl, but the predicted chunk array and "
                "discarded suffix are absent from vla_calls.jsonl; call-site images cannot be "
                "recovered from observation SHA alone."
            ),
            (
                "The serialized plan says truth_for_control=false, but runtime reads native "
                "env.check_success through simulation.success to terminate loops and gate actions; "
                "historical wrapper termination is privileged."
            ),
            (
                "VLA handoff request creation and dispatcher start can be aligned, but there is "
                "no explicit queue wait, enqueue/dequeue, cancellation, or per-action timestamp."
            ),
            (
                "Raw detector scores are not probability calibration evidence. Threshold success "
                "and high score do not establish correctness probability."
            ),
            (
                "B9 text outputs have raw body digest, response, usage and model timing but no "
                "semantic confidence, calibrated uncertainty, image/frame linkage, or action "
                "outcome."
            ),
        ],
        "minimal_probe_recommendation": [
            (
                "On a permitted read-only inference session, record request/body digest, "
                "frame/camera/pixel digest and monotonic capture, enqueue, start, first-token, "
                "finish, and consume times."
            ),
            (
                "For VLA, preserve returned action chunk bytes/hash, observation payload digest, "
                "queue ownership/state and each executed action index/time; record cancellation "
                "acknowledgements and stale-action rejection."
            ),
            (
                "Keep native success, inventory, object pose and held labels in a separate "
                "scoring-side receipt; never make them controller inputs."
            ),
            (
                "Use a development-only labeled set to evaluate detector score calibration; "
                "do not call the 0.35 threshold a calibrated probability."
            ),
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
