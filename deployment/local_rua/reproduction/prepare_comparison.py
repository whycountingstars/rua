import argparse
import ast
import hashlib
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
TASKS = [
    ("libero_10", 4, "development", "identity_and_release"),
    ("libero_10", 7, "development", "persistent_multiobject_effect"),
    ("libero_10", 3, "extension_candidate", "containment_before_drawer_close"),
    ("libero_10", 9, "extension_candidate", "containment_before_microwave_close"),
    ("libero_90", 63, "extension_candidate", "stack_support_during_transport"),
    ("libero_goal", 3, "extension_candidate", "drawer_access_before_insertion"),
    ("libero_90", 76, "development_negative_control", "short_single_object_overhead"),
]
GAPS = {
    ("libero_10", 4): ["color_instance_identity", "plate_region_relation", "release_stability"],
    ("libero_10", 7): ["can_cheese_basket_detection", "basket_containment", "release_stability"],
    ("libero_10", 3): ["bowl_identity", "drawer_containment", "drawer_open_close_state"],
    ("libero_10", 9): ["mug_identity", "microwave_containment", "door_open_close_state"],
    ("libero_90", 63): ["bowl_identity", "stack_support", "tray_relation", "release_stability"],
    ("libero_goal", 3): ["bowl_identity", "drawer_access", "drawer_containment"],
    ("libero_90", 76): ["color_instance_identity", "caddy_region_relation", "release_stability"],
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def source_task_map(path):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "libero_task_map"
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError("literal libero_task_map not found")


def protocol():
    return dict(
        schema="rua.reproduction.comparison.v1",
        campaign="RP-20261211",
        status="preparation_only_not_execution_ready",
        tracks=["original_implementation_reproduction", "matched_adaptation"],
        user_authorized_scope="reproduction_and_matched_experiment_preparation_and_execution",
        runner_enabled=False,
        readiness_is_not_a_new_user_permission_requirement=True,
        training_authorized_by_this_config=False,
        original_implementation_selection="pending_official_asset_review_by_B",
        benchmark_panel_status="development_and_extension_candidates_only",
        arms=[
            dict(id="direct_vla", role="baseline", readiness="historical_entry_exists_not_new_run"),
            dict(id="lean_large_visual_stage_checks", role="baseline", readiness="not_integrated"),
            dict(
                id="local_all_effect_checks",
                role="adapted_baseline",
                readiness="missing_visual_backends",
            ),
            dict(
                id="local_frozen_simple_schedule",
                role="adapted_baseline",
                readiness="missing_visual_backends",
            ),
        ],
        proposed_arm=dict(
            id="selective_evidence_rechecks",
            role="candidate_not_baseline",
            readiness="not_implemented_not_in_pilot_arm_count",
        ),
        task_conditions=[
            dict(id="clean", injected=False),
            dict(id="irrelevant_change", injected=True, parameters_frozen=False),
            dict(id="relevant_effect_invalidated", injected=True, parameters_frozen=False),
        ],
        matching_requirements=[
            "same_frozen_vla_checkpoint_and_action_interface",
            "same_initial_physics_and_decoding_noise_protocol",
            "same_sensor_access_or_explicitly_accounted_extra_views",
            "same_low_level_actions_and_recovery_library_for_mechanism_comparison",
            "same_original_instruction_and_declared_plan_source",
            "same_action_and_wall_clock_budget",
            "same_no_test_time_weight_updates_and_restart_permissions",
            "world_clock_and_action_queue_behavior_during_wait_defined_before_run",
            "all_failed_unknown_and_stopped_episodes_retained",
            "same_semantic_stage_graph_for_staged_mechanism_arms",
            "direct_vla_is_an_end_to_end_reference_not_a_single_factor_ablation",
        ],
        policy_input_allowlist=[
            "rgb",
            "depth",
            "camera_calibration",
            "robot_proprioception",
            "original_instruction",
            "declared_goal_plan",
            "past_legal_observations_and_calls",
        ],
        scoring_only_fields=[
            "object_ground_truth_pose",
            "simulator_contacts",
            "instance_ground_truth_mask",
            "native_predicates",
            "future_outcomes",
            "oracle_branch_choice",
        ],
        output_requirements=[
            "implementation_identity_and_deviations_from_paper",
            "source_commit_and_checkpoint_sha256",
            "task_initial_state_and_input_frame_bindings",
            "native_final_success_and_separate_persistent_effect_diagnostics",
            "visual_backend_actually_executed",
            "pass_fail_unknown_and_full_episode_denominators",
            "model_request_response_and_usage_applicability",
            "input_output_cached_tokens_and_unknown_usage",
            "model_wait_and_episode_wall_clock_separately",
            "view_acquisition_and_action_recovery_restart_costs",
            "all_failures_and_environment_resource_receipts",
        ],
        metric_contract=dict(
            statistical_unit="complete_episode_grouped_by_task_and_verified_layout",
            native_success="official_final_predicates_without_project_rule_replacement",
            diagnostic_completion="separate_identity_relation_release_stability_assessment",
            false_pass="pass_when_valid_scoring_truth_is_negative",
            coverage="non_unknown_checks_divided_by_all_scheduled_checks",
            positive_recall="true_pass_divided_by_all_positive_truth_including_unknown_outputs",
            recovery_rate="recovered_eligible_events_divided_by_all_eligible_events",
            whole_episode_perturbed_success="all_perturbed_episodes_including_unreached_triggers",
            truncated_completion_time="unsuccessful_episodes_charged_full_time_budget",
            token_ratio="undefined_when_reference_tokens_zero_or_usage_unknown",
            latency="record_compute_wait_and_whole_episode_time_separately",
        ),
        pilot_budget_example=dict(
            development_tasks=2,
            independently_verified_initial_layouts_per_task=3,
            conditions=3,
            baseline_arms=4,
            proposed_episodes=72,
            episodes_executed=0,
            final_sample_size_frozen=False,
        ),
        blockers=[
            "official_code_weights_environment_readiness_not_yet_reported",
            "full_identity_relation_release_visual_checks_not_integrated",
            "distinct_layouts_not_verified_for_new_panel",
            "perturbation_parameters_and_budgets_not_frozen",
            "matched_runner_and_large_visual_baseline_not_integrated",
        ],
        legacy_model_wait_ledger=dict(
            source="deployment/local_rua/evaluation/model_wait_ledger.py",
            schema="rua.model_wait.v1",
            modified=False,
        ),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    package = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
    mapping_path = package / "benchmark/libero_suite_task_map.py"
    mapping = source_task_map(mapping_path)
    catalog_path = ROOT / "deployment/local_rua/evaluation/task_fit_catalog.py"
    spec = importlib.util.spec_from_file_location("readonly_task_catalog", catalog_path)
    catalog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(catalog)
    panel = []
    source_hashes = {
        str(mapping_path.relative_to(ROOT)): sha(mapping_path),
        str(catalog_path.relative_to(ROOT)): sha(catalog_path),
    }
    for suite, index, role, factor in TASKS:
        name = mapping[suite][index]
        row = catalog.inspect_task(suite, index, name)
        state = package / "init_files" / suite / (name + ".pruned_init")
        path = package / "bddl_files" / suite / (name + ".bddl")
        row.update(
            panel_role=role,
            mechanism_factor=factor,
            task_id_source="literal_fixed_version_task_map",
            state_file=str(state.relative_to(ROOT)),
            state_file_sha256=sha(state) if state.is_file() else None,
            actual_initial_predicates_checked=False,
            actual_layout_diversity_checked=False,
            actual_new_scene_rendered=False,
            new_policy_episode_executed=False,
            semantic_stage_count="not_inferred_from_goal_count",
            full_visual_verifier_ready=False,
            missing_visual_capabilities=GAPS[(suite, index)],
            new_test_status="not_held_out_existing_task_exposure",
            status="static_inputs_available"
            if row.get("bddl_exists") and row.get("init_exists") and not row.get("parse_error")
            else "static_inputs_failed",
        )
        panel.append(row)
        if path.is_file():
            source_hashes[str(path.relative_to(ROOT))] = sha(path)
        if state.is_file():
            source_hashes[str(state.relative_to(ROOT))] = sha(state)
    current = protocol()
    current["created_shanghai"] = datetime.now(timezone(timedelta(hours=8))).isoformat()
    save(args.out / "comparison_protocol.json", current)
    save(args.out / "task_panel.json", panel)
    save(args.out / "source_hashes.json", source_hashes)
    (args.out / "prepare_source.py").write_bytes(Path(__file__).read_bytes())
    summary = dict(
        status="static_preparation_completed",
        task_candidates=len(panel),
        static_inputs_available=sum(row["status"] == "static_inputs_available" for row in panel),
        bddl_parse_errors=[row for row in panel if row.get("parse_error")],
        official_reproduction_completed=False,
        execution_ready=False,
        new_policy_episodes=0,
        new_model_calls=0,
        new_simulation_calls=0,
        source_files_unchanged=all(
            sha(ROOT / path) == digest for path, digest in source_hashes.items()
        ),
        metadata_only_no_torch_or_pickle_loading=True,
    )
    save(args.out / "summary.json", summary)
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
