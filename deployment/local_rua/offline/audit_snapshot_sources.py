import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCES = {
    "local_simulation": ROOT / "deployment/hybrid/simulation.py",
    "episode_runner": ROOT / "deployment/hybrid/run_episode.py",
    "agent_dispatcher": ROOT / "deployment/hybrid/agent_tools.py",
    "action_chunk_consumer": ROOT / "deployment/hybrid/execution.py",
    "libero_wrapper": ROOT / "external/LIBERO-PRO/liberopro/liberopro/envs/env_wrapper.py",
    "libero_bddl_base": ROOT / "external/LIBERO-PRO/liberopro/liberopro/envs/bddl_base_domain.py",
    "libero_tabletop_task": ROOT
    / "external/LIBERO-PRO/liberopro/liberopro/envs/problems/libero_tabletop_manipulation.py",
    "libero_object_states": ROOT
    / "external/LIBERO-PRO/liberopro/liberopro/envs/object_states/base_object_states.py",
    "robosuite_mj_state": ROOT / ".venv/Lib/site-packages/robosuite/utils/binding_utils.py",
    "robosuite_base_env": ROOT / ".venv/Lib/site-packages/robosuite/environments/base.py",
    "robosuite_robot_env": ROOT / ".venv/Lib/site-packages/robosuite/environments/robot_env.py",
    "robosuite_robot": ROOT / ".venv/Lib/site-packages/robosuite/robots/robot.py",
    "robosuite_composite_controller": ROOT
    / ".venv/Lib/site-packages/robosuite/controllers/composite/composite_controller.py",
    "robosuite_osc_controller": ROOT
    / ".venv/Lib/site-packages/robosuite/controllers/parts/arm/osc.py",
    "robosuite_gripper_controller": ROOT
    / ".venv/Lib/site-packages/robosuite/controllers/parts/gripper/gripper_controller.py",
    "numpy_observables": ROOT / ".venv/Lib/site-packages/robosuite/utils/observables.py",
}
OUT = ROOT / "runs/B_local_rua_audit_20261208/snapshot_source_audit.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    hashes = {name: sha(path) for name, path in SOURCES.items()}
    report = {
        "scope": "Static source audit only; no environment/replay was run.",
        "source_sha256": hashes,
        "checked_at_local": "2026-12-08",
        "source_locations": {
            "flat_state_wrapper": (
                "external/LIBERO-PRO/liberopro/liberopro/envs/env_wrapper.py:128-163"
            ),
            "flat_state_fields": (
                ".venv/Lib/site-packages/robosuite/utils/binding_utils.py:219-247,1152-1181"
            ),
            "robosuite_python_time_cache": (
                ".venv/Lib/site-packages/robosuite/environments/base.py:133-144,344-354,378-387"
            ),
            "observable_rng_and_timer": (
                ".venv/Lib/site-packages/robosuite/utils/observables.py:193-267"
            ),
            "task_postprocess": (
                "external/LIBERO-PRO/liberopro/liberopro/envs/"
                "bddl_base_domain.py:808-832; problems/libero_tabletop_manipulation.py:167-190"
            ),
            "controller_python_state": (
                ".venv/Lib/site-packages/robosuite/controllers/parts/"
                "arm/osc.py:214-215,306-349,520-542"
            ),
            "robot_reset_buffers": ".venv/Lib/site-packages/robosuite/robots/robot.py:234-300",
        },
        "coverage": {
            "mujoco_flat_state": {
                "implementation": "MjSimState flatten/decode; Sim set_state_from_flattened",
                "includes": ["sim.data.time", "sim.data.qpos", "sim.data.qvel"],
                "explicitly_not_in_flat_state": [
                    "sim.data.ctrl",
                    "sim.data.act (assert model.na == 0 in decoder)",
                    "MuJoCo warmstart/plugin/contact solver and derived fields",
                    "robosuite environment counters/cache",
                    "robot/controller state",
                    "environment and process RNG",
                    "task postprocess/model visualization mutations",
                    "inflight network/action request state",
                ],
                "after_restore_required_by_source": [
                    "sim.forward()",
                    "check_success()",
                    "task._post_process()",
                    "_update_observables(force=True)",
                ],
            },
            "task_state": {
                "object_states": (
                    "Predicates mostly read sim geometry/joints/contacts; "
                    "task owns Python registries."
                ),
                "postprocess": (
                    "Per-step _post_action calls _post_process; task tracks visual "
                    "state and updates model.site_rgba."
                ),
                "restore_side_effect": (
                    "regenerate_obs_from_state calls success check (return ignored), "
                    "postprocess and observable refresh; equivalence and tracked-state "
                    "idempotency are unverified. Caller must assign returned obs."
                ),
                "coverage": "not captured by MjSimState",
            },
            "random_state": {
                "BDDL_seed_method": "calls process-global np.random.seed(seed)",
                "robosuite_rng": (
                    "BaseEnv owns default_rng; Robot.reset can consume it for joint noise."
                ),
                "other_rngs": "Python/torch/model sampling RNG is outside the flat state.",
                "restore_coverage": (
                    "No RNG get/set API in the reviewed project snapshot path; this "
                    "static audit does not enumerate every possible task/model stream."
                ),
            },
            "robot_and_controller": {
                "LocalSimulation_reference": ("Stores OSC controller; exposes no snapshot method."),
                "controller_python_state_examples": [
                    "goal_pos/goal_ori",
                    "position/orientation interpolator state",
                    "goal update mode and reference-frame state",
                    "recent action/torque/EEF rolling buffers",
                    "gripper previous_qpos/current_action",
                    "robot recent_qpos/recent_actions/recent_torques",
                ],
                "reset_behavior": (
                    "Robot.reset rebuilds controller and resets buffers/goals; "
                    "not checkpoint restore."
                ),
                "restore_coverage": "not captured by MuJoCo qpos/qvel/time",
            },
            "time_and_observables": {
                "physics_time": "Included as sim.data.time.",
                "robosuite_time": (
                    "BaseEnv cur_time/timestep/done and LocalSimulation.steps "
                    "are separate Python fields."
                ),
                "capture_time": (
                    "Monotonic capture clock origin is process-local; restore must "
                    "preserve the domain or record an explicit rebase mapping."
                ),
                "observables": (
                    "_obs_cache and Observable timer/value/sample fields are "
                    "outside the flat state."
                ),
                "observable_restore_side_effect": (
                    "Forced update changes timer/cache/sample state and calls delayer; "
                    "RNG advances only if configured processing is stochastic."
                ),
                "renderer": (
                    "Offscreen context persists; pixel identity after restore is unverified."
                ),
            },
            "action_rpc_queue": {
                "historical_dispatch": (
                    "VLA predict is synchronous; physics waits until response."
                ),
                "queue": "No persistent queue; consume_chunk gates each action.",
                "requests": (
                    "Router pending/active and dispatcher receipts are Python state, "
                    "not snapshotted."
                ),
                "branch_requirement": (
                    "Require no in-flight RPC and no remaining action chunk; "
                    "legacy logs cannot restore these."
                ),
            },
            "local_simulation_python_state": {
                "fields": ["steps", "max_steps", "success", "obs", "trajectory"],
                "durability": (
                    "trajectory is buffered in memory and written to actions.jsonl "
                    "from close(); crash recovery is unverified."
                ),
                "restore_coverage": "not captured by MuJoCo flat state",
                "observation_restore": (
                    "regenerate_obs_from_state returns a new observation; caller must "
                    "assign LocalSimulation.obs."
                ),
                "success_check": (
                    "The helper invokes check_success but discards its return; no source "
                    "evidence that this call changes LocalSimulation.success."
                ),
            },
            "static_gate": {
                "full_checkpoint_restore_verified": False,
                "repeat_replay_equivalence_verified": False,
                "same_image_and_depth_after_restore_verified": False,
                "same_rng_after_restore_verified": False,
                "same_controller_state_after_restore_verified": False,
                "queue_cancel_acknowledgement_verified": False,
                "gate0_pass": False,
            },
        },
        "replay_equivalence_plan_not_run": [
            (
                "Choose a legal checkpoint with no RPC/action in flight; hash "
                "sim/task/controller/RNG/observable/queue state."
            ),
            (
                "Replay identical actions from independent restores; compare state, "
                "EEF, images, depth and clocks each step."
            ),
            (
                "Run a short branch, restore, replay baseline and compare; "
                "record restore side effects."
            ),
            (
                "Only after predeclared equivalence passes consider repeated matched-RNG "
                "branches; no labels are made here."
            ),
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
