import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / "runs/A_hybrid_20261204_paired_v1"
OUT = ROOT / "runs/B_local_rua_package1/source_audit.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    plan = json.loads((RUN / "plan.json").read_text(encoding="utf-8"))
    plan_sha256 = sha(RUN / "plan.json")
    episodes = json.loads((RUN / "episodes.json").read_text(encoding="utf-8"))
    run_plan = json.loads((RUN / "hybrid_t0_s0/plan.json").read_text(encoding="utf-8"))
    source = RUN / "hybrid_t0_s0/source/run_episode.py"
    router = RUN / "hybrid_t0_s0/source/routing.py"
    code = source.read_text(encoding="utf-8")
    router_code = router.read_text(encoding="utf-8")
    sim_code = (RUN / "hybrid_t0_s0/source/simulation.py").read_text(encoding="utf-8")
    selected = [
        row
        for row in episodes
        if row["job"]["mode"] == "hybrid" and row["result"].get("environment_success")
    ]
    report = {
        "source_run": str(RUN.relative_to(ROOT)),
        "aggregate_plan_sha256": plan_sha256,
        "episodes_sha256": sha(RUN / "episodes.json"),
        "source_sha256": sha(source),
        "router_sha256": sha(router),
        "candidate_policy_sha256": sha(
            ROOT / "deployment/local_rua/skills_candidates/visual_pregrasp/policy.py"
        ),
        "candidate_manifest_sha256": sha(
            ROOT / "deployment/local_rua/skills_candidates/visual_pregrasp/skill.json"
        ),
        "read_only_protocol_sha256": sha(
            ROOT / "docs/research/B/local_rua/readonly-protocol-proposal.v0.json"
        ),
        "selected_rows": [
            {
                "task": row["job"]["task"],
                "target_supplied_by_cli": row["job"].get("target"),
                "native_success": row["result"].get("environment_success"),
                "perception_calls": row["result"].get("perception_calls"),
                "vla_calls": row["result"].get("vla_calls"),
                "total_control_s": row["result"].get("control_s"),
                "initial_pixel_sha256": row["result"].get("initial_pixel_sha256"),
            }
            for row in selected
        ],
        "source_gate_audit": {
            "truth_for_control_declared_false": run_plan.get("truth_for_control") is False,
            "runtime_reads_native_success_for_termination_or_action_gating": (
                "simulation.success" in code and "self.env.check_success()" in sim_code
            ),
            "runtime_reads_objects_dict_for_category_gate": "simulation.env.env.objects_dict"
            in code,
            "target_injected_by_command_line": 'parser.add_argument("--target", required=True)'
            in code,
            "vision_depth_calibration_used_for_surface": all(
                key in code
                for key in ["locator.observe", 'capture["depth"]', 'capture["intrinsic"]']
            ),
            "pregrasp_approach_bounded_and_observation_derived": all(
                key in router_code for key in ["pregrasp_world_m", "max_waypoint_distance_m"]
            )
            and all(key in code for key in ['capture["depth"]', 'capture["intrinsic"]']),
            "resulting_claim": (
                "Two assisted hybrid episodes ended in native success, but target was "
                "CLI-supplied and category uniqueness used objects_dict; native success also "
                "gated wrapper termination. "
                "This supports only a bounded "
                "approach-to-pregrasp procedure reference, not autonomous target "
                "selection, full skill qualification, or an unprivileged success claim."
            ),
        },
        "historical_serving_config": {
            "suite": plan.get("suite"),
            "seed": plan.get("seed"),
            "vla_endpoint_at_run_time": run_plan["args"].get("vla_endpoint"),
            "locator_endpoint_at_run_time": run_plan["args"].get("locator_endpoint"),
            "onnx_sha256": plan.get("onnx_sha256"),
            "source_checkpoint_sha256": plan.get("source_checkpoint_sha256"),
            "max_steps": plan.get("max_steps"),
            "max_vla_chunks": plan.get("max_vla_chunks"),
            "episode_budget_s": plan.get("budget_s"),
            "planner_model_calls": plan.get("planner_model_calls"),
            "coder4b_calls": plan.get("coder4b_calls"),
            "present_day_service_state": "not inferred from the historical run",
        },
        "model_generation": {
            "status": "not_run",
            "reason": "No model call was needed for this source-derived draft",
        },
        "hidden_evaluation_labels_read": False,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
