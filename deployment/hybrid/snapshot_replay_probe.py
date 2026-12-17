import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
from simulation import LocalSimulation

ROOT = Path(os.environ.get("RUA_LOCAL_ROOT", Path(__file__).absolute().parents[2]))


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def json_value(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Unsupported report value: {type(value).__name__}")


def capture(simulation):
    observation = simulation.vla_observation()
    env = simulation.env.env
    state = np.asarray(simulation.env.get_sim_state()).copy()
    observables = {
        name: {
            "time_since_last_sample": float(item._time_since_last_sample),
            "current_delay": float(item._current_delay),
            "sampled": bool(item._sampled),
            "value_sha256": digest(item._current_observed_value),
        }
        for name, item in env._observables.items()
    }
    main = observation["main_images"].copy()
    wrist = observation["wrist_images"].copy()
    return {
        "mujoco_state": state,
        "mujoco_state_sha256": digest(state),
        "mujoco_time": float(state[0]),
        "env_cur_time": float(env.cur_time),
        "env_timestep": int(env.timestep),
        "env_done": bool(env.done),
        "local_steps": int(simulation.steps),
        "eef": np.asarray(simulation.obs["robot0_eef_pos"]).copy(),
        "gripper": np.asarray(simulation.obs["robot0_gripper_qpos"]).copy(),
        "observables": observables,
        "main_image": main,
        "wrist_image": wrist,
        "main_sha256": digest(main),
        "wrist_sha256": digest(wrist),
    }


def repeated_render(env, camera):
    first = np.asarray(env.sim.render(width=256, height=256, camera_name=camera)[::-1]).copy()
    second = np.asarray(env.sim.render(width=256, height=256, camera_name=camera)[::-1]).copy()
    return {
        "camera": camera,
        "first_sha256": digest(first),
        "second_sha256": digest(second),
        "sha_matches": digest(first) == digest(second),
        "mean_abs_diff": float(np.abs(first.astype(np.int16) - second.astype(np.int16)).mean()),
        "changed_pixel_fraction": float(np.any(first != second, axis=-1).mean()),
    }


def run_sequence(simulation, actions):
    rows = []
    for action in actions:
        simulation.obs, _, _, _ = simulation.env.step(action)
        simulation.steps += 1
        rows.append(capture(simulation))
    return rows


def state_diff(left, right):
    common = left["observables"].keys() & right["observables"].keys()
    differences = {}
    for name in common:
        a, b = left["observables"][name], right["observables"][name]
        differences[name] = {
            "timer_abs_diff": abs(a["time_since_last_sample"] - b["time_since_last_sample"]),
            "delay_abs_diff": abs(a["current_delay"] - b["current_delay"]),
            "sampled_matches": a["sampled"] == b["sampled"],
            "value_sha_matches": a["value_sha256"] == b["value_sha256"],
        }
    return {
        "mujoco_state_max_abs_diff": float(
            np.abs(left["mujoco_state"] - right["mujoco_state"]).max(initial=0)
        ),
        "env_timestep_matches": left["env_timestep"] == right["env_timestep"],
        "env_cur_time_abs_diff": abs(left["env_cur_time"] - right["env_cur_time"]),
        "local_steps_match": left["local_steps"] == right["local_steps"],
        "main_image_sha_matches": left["main_sha256"] == right["main_sha256"],
        "wrist_image_sha_matches": left["wrist_sha256"] == right["wrist_sha256"],
        "observable_count": len(common),
        "observables_with_timer_difference": sum(
            item["timer_abs_diff"] > 0 for item in differences.values()
        ),
        "observables_with_value_difference": sum(
            not item["value_sha_matches"] for item in differences.values()
        ),
        "observables_with_sample_flag_difference": sum(
            not item["sampled_matches"] for item in differences.values()
        ),
        "max_observable_timer_abs_diff": max(
            (item["timer_abs_diff"] for item in differences.values()), default=0
        ),
        "observable_differences": differences,
    }


def add_numeric_arrays(value, prefix, arrays, seen=None, depth=0):
    seen = set() if seen is None else seen
    if depth > 5 or id(value) in seen:
        return
    if isinstance(value, np.ndarray):
        if value.dtype.kind in "biufc":
            arrays[prefix] = value.copy()
        return
    if isinstance(value, np.generic):
        arrays[prefix] = np.asarray(value)
        return
    if isinstance(value, (str, bytes, bool, int, float, type(None))):
        return
    seen.add(id(value))
    if isinstance(value, dict):
        for key, item in value.items():
            add_numeric_arrays(item, f"{prefix}/{key}", arrays, seen, depth + 1)
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            add_numeric_arrays(item, f"{prefix}/{index}", arrays, seen, depth + 1)
        return
    state = getattr(value, "__dict__", None)
    if isinstance(state, dict):
        blocked = {"sim", "model", "env", "robot", "robot_model", "_sim", "_model"}
        for key, item in state.items():
            if key not in blocked and not key.startswith("_ref_"):
                add_numeric_arrays(item, f"{prefix}/{key}", arrays, seen, depth + 1)


def snapshot_components(simulation, stage):
    env = simulation.env.env
    arrays = {}
    add_numeric_arrays(simulation.obs, f"{stage}/local_observation", arrays)
    data = env.sim.data
    for name in (
        "ctrl",
        "act",
        "qacc_warmstart",
        "qfrc_applied",
        "xfrc_applied",
        "mocap_pos",
        "mocap_quat",
        "userdata",
        "eq_active",
    ):
        if hasattr(data, name):
            add_numeric_arrays(getattr(data, name), f"{stage}/mujoco_aux/{name}", arrays)
    arrays[f"{stage}/project_state"] = np.asarray(
        [env.cur_time, env.timestep, env.done, simulation.steps], dtype=np.float64
    )
    for name, value in env._obs_cache.items():
        add_numeric_arrays(value, f"{stage}/cache/{name}", arrays)
    for name, observable in env._observables.items():
        add_numeric_arrays(
            observable._current_observed_value,
            f"{stage}/observable/{name}",
            arrays,
        )
    add_numeric_arrays(env.sim.model.site_rgba, f"{stage}/task/site_rgba", arrays)
    for index, object_state in enumerate(getattr(env, "tracking_object_states_change", [])):
        add_numeric_arrays(object_state, f"{stage}/task/object_state/{index}", arrays)
    for name in (
        "goal_pos",
        "goal_ori",
        "relative_ori",
        "ori_ref",
        "origin_pos",
        "origin_ori",
        "ref_pos",
        "ref_ori_mat",
        "interpolator_pos",
        "interpolator_ori",
    ):
        if hasattr(simulation.controller, name):
            add_numeric_arrays(
                getattr(simulation.controller, name),
                f"{stage}/controller/{name}",
                arrays,
            )
    robot = simulation.env.robots[0]
    for arm, gripper in robot.gripper.items():
        add_numeric_arrays(gripper, f"{stage}/robot/gripper/{arm}", arrays)
    for name in (
        "recent_qpos",
        "recent_actions",
        "recent_torques",
        "recent_ee_forcetorques",
        "recent_ee_pose",
        "recent_ee_vel",
        "recent_ee_vel_buffer",
    ):
        if hasattr(robot, name):
            add_numeric_arrays(getattr(robot, name), f"{stage}/robot/{name}", arrays)
    add_numeric_arrays(np.random.get_state()[1], f"{stage}/rng/numpy_global", arrays)
    add_numeric_arrays(random.getstate(), f"{stage}/rng/python_global", arrays)
    numpy_state = np.random.get_state()
    arrays[f"{stage}/rng/numpy_global_meta"] = np.asarray(
        json.dumps(
            {
                "algorithm": numpy_state[0],
                "position": int(numpy_state[2]),
                "has_gauss": int(numpy_state[3]),
                "cached_gaussian": float(numpy_state[4]),
            }
        )
    )
    arrays[f"{stage}/rng/python_global_json"] = np.asarray(
        json.dumps(random.getstate(), default=json_value)
    )
    if hasattr(env, "rng"):
        state = env.rng.bit_generator.state
        arrays[f"{stage}/rng/environment_json"] = np.asarray(json.dumps(state, default=json_value))
    import torch

    arrays[f"{stage}/rng/torch_cpu"] = torch.random.get_rng_state().cpu().numpy().copy()
    return arrays


def object_at_path(root, parts):
    value = root
    for part in parts:
        if isinstance(value, dict):
            value = value[part]
        elif isinstance(value, (list, tuple)):
            value = value[int(part)]
        else:
            value = getattr(value, part)
    return value


def assign_numeric_path(root, path, source):
    parts = path.split("/")
    parent = object_at_path(root, parts[:-1])
    name = parts[-1]
    value = source.copy()
    if isinstance(parent, dict):
        parent[name] = value
    elif isinstance(parent, list):
        parent[int(name)] = value
    elif isinstance(getattr(parent, name, None), np.ndarray):
        current = getattr(parent, name)
        if current.shape == value.shape:
            current[...] = value
        else:
            setattr(parent, name, value)
    else:
        setattr(parent, name, value)


def tuple_tree(value):
    return tuple(tuple_tree(item) for item in value) if isinstance(value, list) else value


def restore_checkpoint_candidate(
    simulation, flat_state, arrays, prefix, summary, restore_controller_robot
):
    env = simulation.env.env
    simulation.env.set_state(flat_state)
    for name in (
        "ctrl",
        "act",
        "qfrc_applied",
        "xfrc_applied",
        "mocap_pos",
        "mocap_quat",
        "userdata",
        "eq_active",
    ):
        key = f"{prefix}/mujoco_aux/{name}"
        if key in arrays and hasattr(env.sim.data, name):
            target = getattr(env.sim.data, name)
            target[...] = arrays[key]
    simulation.env.sim.forward()
    warmstart = f"{prefix}/mujoco_aux/qacc_warmstart"
    if warmstart in arrays:
        env.sim.data.qacc_warmstart[...] = arrays[warmstart]
    array_keys = arrays.files if hasattr(arrays, "files") else arrays.keys()
    for key in array_keys:
        if restore_controller_robot and key.startswith(f"{prefix}/controller/"):
            assign_numeric_path(
                simulation.controller, key.split(f"{prefix}/controller/", 1)[1], arrays[key]
            )
        elif restore_controller_robot and key.startswith(f"{prefix}/robot/"):
            assign_numeric_path(
                simulation.env.robots[0], key.split(f"{prefix}/robot/", 1)[1], arrays[key]
            )
        elif key.startswith(f"{prefix}/task/object_state/"):
            parts = key.split(f"{prefix}/task/object_state/", 1)[1].split("/")
            object_state = env.tracking_object_states_change[int(parts[0])]
            assign_numeric_path(object_state, "/".join(parts[1:]), arrays[key])
    site_key = f"{prefix}/task/site_rgba"
    if site_key in arrays:
        env.sim.model.site_rgba[...] = arrays[site_key]
    for key in array_keys:
        if key.startswith(f"{prefix}/cache/"):
            name = key.split(f"{prefix}/cache/", 1)[1]
            env._obs_cache[name] = arrays[key].copy()
        elif key.startswith(f"{prefix}/observable/"):
            name = key.split(f"{prefix}/observable/", 1)[1]
            env._observables[name]._current_observed_value = arrays[key].copy()
    for name, state in summary["observables"].items():
        observable = env._observables[name]
        observable._time_since_last_sample = state["time_since_last_sample"]
        observable._current_delay = state["current_delay"]
        observable._sampled = state["sampled"]
    project = arrays[f"{prefix}/project_state"]
    env.cur_time, env.timestep, env.done = float(project[0]), int(project[1]), bool(project[2])
    simulation.steps = int(project[3])
    simulation.success = False
    simulation.trajectory = []
    env.rng.bit_generator.state = json.loads(str(arrays[f"{prefix}/rng/environment_json"]))
    numpy_meta = json.loads(str(arrays[f"{prefix}/rng/numpy_global_meta"]))
    np.random.set_state(
        (
            numpy_meta["algorithm"],
            arrays[f"{prefix}/rng/numpy_global"].copy(),
            numpy_meta["position"],
            numpy_meta["has_gauss"],
            numpy_meta["cached_gaussian"],
        )
    )
    random.setstate(tuple_tree(json.loads(str(arrays[f"{prefix}/rng/python_global_json"]))))
    import torch

    torch.random.set_rng_state(torch.from_numpy(arrays[f"{prefix}/rng/torch_cpu"].copy()))
    simulation.obs = {
        key.split(f"{prefix}/local_observation/", 1)[1]: arrays[key].copy()
        for key in array_keys
        if key.startswith(f"{prefix}/local_observation/")
    }


def compare(reference, replay):
    if len(reference) != len(replay):
        raise ValueError("Replay length differs from reference")
    rows = []
    for left, right in zip(reference, replay, strict=True):
        delta = np.abs(left["mujoco_state"] - right["mujoco_state"])
        rows.append(
            {
                "reference_step": left["local_steps"],
                "replay_step": right["local_steps"],
                "action_step_matches": left["local_steps"] == right["local_steps"],
                "env_timestep_matches": left["env_timestep"] == right["env_timestep"],
                "env_cur_time_abs_diff": abs(left["env_cur_time"] - right["env_cur_time"]),
                "mujoco_time_abs_diff": abs(left["mujoco_time"] - right["mujoco_time"]),
                "mujoco_state_max_abs_diff": float(delta.max(initial=0)),
                "eef_max_abs_diff": float(np.abs(left["eef"] - right["eef"]).max(initial=0)),
                "gripper_max_abs_diff": float(
                    np.abs(left["gripper"] - right["gripper"]).max(initial=0)
                ),
                "main_image_mean_abs_diff": float(
                    np.abs(
                        left["main_image"].astype(np.int16) - right["main_image"].astype(np.int16)
                    ).mean()
                ),
                "main_image_changed_pixel_fraction": float(
                    np.any(left["main_image"] != right["main_image"], axis=-1).mean()
                ),
                "wrist_image_mean_abs_diff": float(
                    np.abs(
                        left["wrist_image"].astype(np.int16) - right["wrist_image"].astype(np.int16)
                    ).mean()
                ),
                "observable_state_matches": left["observables"] == right["observables"],
                "main_image_sha_matches": left["main_sha256"] == right["main_sha256"],
                "wrist_image_sha_matches": left["wrist_sha256"] == right["wrist_sha256"],
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    args.out = args.out.absolute()
    args.out.mkdir(parents=True, exist_ok=False)
    import robosuite.models

    robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
    simulation = None
    active_simulations = []
    started = time.monotonic()
    try:
        simulation = LocalSimulation(args.suite, args.task, args.seed, args.steps + 16, args.out)
        active_simulations.append(simulation)
        checkpoint = capture(simulation)
        checkpoint_state = checkpoint["mujoco_state"].copy()
        checkpoint_steps = simulation.steps
        checkpoint_observation_keys = sorted(simulation.obs)
        component_arrays = snapshot_components(simulation, "checkpoint")
        render_baseline = [
            repeated_render(simulation.env, "agentview"),
            repeated_render(simulation.env, "robot0_eye_in_hand"),
        ]
        actions = [np.array([0, 0, 0, 0, 0, 0, -1], dtype=float) for _ in range(args.steps)]
        reference = run_sequence(simulation, actions)
        reference_summary = capture(simulation)
        before_restore = capture(simulation)
        component_arrays.update(snapshot_components(simulation, "before_restore"))
        restore_stages = []

        def record_restore_stage(name):
            row = capture(simulation)
            component_arrays.update(snapshot_components(simulation, name))
            restore_stages.append(
                {"stage": name, "diff_from_checkpoint": state_diff(checkpoint, row)}
            )

        simulation.env.set_state(checkpoint_state)
        record_restore_stage("after_flat_state_write")
        simulation.env.sim.forward()
        record_restore_stage("after_forward")
        simulation.env.check_success()
        record_restore_stage("after_success_check")
        simulation.env._post_process()
        record_restore_stage("after_postprocess")
        simulation.env._update_observables(force=True)
        record_restore_stage("after_observable_refresh")
        simulation.obs = simulation.env.env._get_observations()
        record_restore_stage("after_observation_build")
        simulation.steps = checkpoint_steps
        simulation.success = False
        simulation.trajectory = []
        restore_boundary = capture(simulation)
        replay = run_sequence(simulation, actions)
        replay_summary = capture(simulation)
        candidate_arms = []
        for name, restore_ctrl_robot in (
            ("clock_observation_only", False),
            ("clock_observation_controller_robot", True),
        ):
            repeats = []
            for repeat_index in range(args.repeats):
                restore_checkpoint_candidate(
                    simulation,
                    checkpoint_state,
                    component_arrays,
                    "checkpoint",
                    checkpoint,
                    restore_ctrl_robot,
                )
                arm_boundary = capture(simulation)
                arm_replay = run_sequence(simulation, actions)
                arm_summary = capture(simulation)
                repeats.append(
                    {
                        "repeat": repeat_index,
                        "boundary_diff": state_diff(checkpoint, arm_boundary),
                        "summary": {
                            key: value
                            for key, value in arm_summary.items()
                            if key not in {"mujoco_state", "main_image", "wrist_image"}
                        },
                        "per_step": compare(reference, arm_replay),
                    }
                )
            candidate_arms.append(
                {
                    "name": name,
                    "controller_robot_restored": restore_ctrl_robot,
                    "repeats": repeats,
                }
            )
        simulation.env.close()
        active_simulations.remove(simulation)
        simulation = None
        repeat_out = args.out / "fresh_repeat"
        repeat_out.mkdir()
        fresh = LocalSimulation(args.suite, args.task, args.seed, args.steps + 16, repeat_out)
        active_simulations.append(fresh)
        fresh_initial = capture(fresh)
        fresh_repeat = run_sequence(fresh, actions)
        fresh_summary = capture(fresh)
        fresh_initial_comparison = {
            "mujoco_state_max_abs_diff": float(
                np.abs(checkpoint["mujoco_state"] - fresh_initial["mujoco_state"]).max(initial=0)
            ),
            "env_timestep_matches": checkpoint["env_timestep"] == fresh_initial["env_timestep"],
            "env_cur_time_abs_diff": abs(
                checkpoint["env_cur_time"] - fresh_initial["env_cur_time"]
            ),
            "main_image_sha_matches": checkpoint["main_sha256"] == fresh_initial["main_sha256"],
            "wrist_image_sha_matches": checkpoint["wrist_sha256"] == fresh_initial["wrist_sha256"],
        }
        component_path = args.out / "restore_component_arrays.npz"
        np.savez_compressed(component_path, **component_arrays)
        component_manifest = {
            key: {"shape": list(value.shape), "dtype": str(value.dtype), "sha256": digest(value)}
            for key, value in component_arrays.items()
        }
        report = {
            "schema": "rua.local.flat_state_restore_probe.v0",
            "status": "partial_flat_state_restore_probe_not_gate0_pass",
            "scope": "Fixed actions; no model or success input to action selection.",
            "suite": args.suite,
            "task": args.task,
            "seed": args.seed,
            "python_version": sys.version,
            "source_sha256": {
                "deployment/hybrid/snapshot_replay_probe.py": file_sha256(__file__),
                "deployment/hybrid/simulation.py": file_sha256(
                    ROOT / "deployment/hybrid/simulation.py"
                ),
                "external/LIBERO-PRO/liberopro/liberopro/envs/env_wrapper.py": file_sha256(
                    ROOT / "external/LIBERO-PRO/liberopro/liberopro/envs/env_wrapper.py"
                ),
                "robosuite/binding_utils.py": file_sha256(
                    Path(__import__("robosuite").__file__).parent / "utils" / "binding_utils.py"
                ),
                "robosuite/observables.py": file_sha256(
                    Path(__import__("robosuite").__file__).parent / "utils" / "observables.py"
                ),
            },
            "actions_per_pass": args.steps,
            "restore_repeats_per_arm": args.repeats,
            "checkpoint_local_step": checkpoint_steps,
            "checkpoint_observation_keys": checkpoint_observation_keys,
            "action_sequence": [action.tolist() for action in actions],
            "checkpoint": {
                key: value
                for key, value in checkpoint.items()
                if key not in {"mujoco_state", "main_image", "wrist_image"}
            },
            "no_step_no_restore_render_baseline": render_baseline,
            "before_restore_summary": {
                key: value
                for key, value in before_restore.items()
                if key not in {"mujoco_state", "main_image", "wrist_image"}
            },
            "restore_stages": restore_stages,
            "raw_component_arrays": {
                "artifact": str(
                    component_path.relative_to(Path(__file__).resolve().parents[2])
                ).replace("\\", "/"),
                "sha256": file_sha256(component_path),
                "array_count": len(component_arrays),
                "manifest": component_manifest,
            },
            "immediate_restore_boundary_diff": state_diff(checkpoint, restore_boundary),
            "reference_summary": {
                key: value
                for key, value in reference_summary.items()
                if key not in {"mujoco_state", "main_image", "wrist_image"}
            },
            "replay_summary": {
                key: value
                for key, value in replay_summary.items()
                if key not in {"mujoco_state", "main_image", "wrist_image"}
            },
            "manual_checkpoint_ablation_arms": candidate_arms,
            "fresh_same_seed_initial_comparison": fresh_initial_comparison,
            "fresh_same_seed_summary": {
                key: value
                for key, value in fresh_summary.items()
                if key not in {"mujoco_state", "main_image", "wrist_image"}
            },
            "per_step": compare(reference, replay),
            "fresh_same_seed_per_step": compare(reference, fresh_repeat),
            "wall_elapsed_s": time.monotonic() - started,
            "model_requests": 0,
            "policy_selector_used": False,
            "native_success_used_for_control": False,
            "restore_method": (
                "Staged reproduction of env_wrapper.regenerate_obs_from_state order."
            ),
            "gate0_pass": False,
            "limitations": [
                "This probes flat-state restoration, not a complete project checkpoint.",
                "It is one task/seed and does not estimate reliability or layout generalization.",
                "Depth hashes, scorer predicates and hidden labels are not included.",
            ],
        }
        (args.out / "report.json").write_text(
            json.dumps(report, indent=2, default=json_value), encoding="utf-8"
        )
        print(json.dumps({key: report[key] for key in ("status", "wall_elapsed_s", "per_step")}))
    finally:
        for current in active_simulations:
            current.env.close()


if __name__ == "__main__":
    main()
