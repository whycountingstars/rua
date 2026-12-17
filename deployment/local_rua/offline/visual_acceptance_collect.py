import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
ROOT = Path(os.environ["RUA_LOCAL_ROOT"])
sys.path[:0] = [str(ROOT / "deployment/hybrid"), str(ROOT / "deployment/local_rua/runtime")]
from simulation import LocalSimulation  # noqa: E402


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def truth(sim):
    env, physics = sim.env.env, sim.env.sim
    goals = env.parsed_problem["goal_state"]
    objects = {}
    for name, body in env.obj_body_id.items():
        objects[name] = dict(
            position_m=physics.data.body_xpos[body].tolist(),
            quaternion_wxyz=physics.data.body_xquat[body].tolist(),
            linear_velocity_m_s=physics.data.get_body_xvelp(
                physics.model.body_id2name(body)
            ).tolist(),
            angular_velocity_rad_s=physics.data.get_body_xvelr(
                physics.model.body_id2name(body)
            ).tolist(),
            robot_contact=False,
            nonrobot_contact=False,
        )
    mapping = env.model.geom_ids_to_instances
    for index in range(physics.data.ncon):
        contact = physics.data.contact[index]
        if contact.efc_address < 0 or contact.dist > 0:
            continue
        a, b = mapping.get(int(contact.geom1), ""), mapping.get(int(contact.geom2), "")
        for name, other in ((a, b), (b, a)):
            if name in objects and name != other:
                robot = other.startswith(("Panda", "RethinkMount"))
                objects[name]["robot_contact" if robot else "nonrobot_contact"] = True
    return dict(
        step=sim.steps,
        simulation_time_s=float(physics.data.time),
        native_success=bool(sim.env.check_success()),
        goal_values=[bool(env._eval_predicate(g)) for g in goals],
        objects=objects,
    )


def collect_case(case, out, stride):
    source = ROOT / case["source"]
    config = json.loads((source / "config.json").read_bytes())
    original = json.loads((source / "result.json").read_bytes())
    actions = rows(source / "actions.jsonl")
    assert digest(source / "actions.jsonl") == case["actions_sha256"]
    random.seed(config["seed"])
    np.random.seed(config["seed"])
    import robosuite.models

    robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
    out.mkdir()
    (out / "inputs").mkdir()
    (out / "evaluation_only").mkdir()
    sim = LocalSimulation(config["suite"], config["task"], config["seed"], config["max_steps"], out)
    report = dict(
        case_id=case["case_id"],
        source=case["source"],
        actions_sha256=case["actions_sha256"],
        initial_state_matches=hashlib.sha256(
            sim.env.sim.get_state().flatten().tobytes()
        ).hexdigest()
        == original["initial_state_sha256"],
        initial_pixels_match=sim.initial_digest == original["initial_pixel_sha256"],
        max_eef_error_m=0.0,
        native_success_mismatches=0,
        sampled_frames=0,
        action_replay_only=True,
        fresh_policy_episode=False,
        independent_layouts=1,
    )
    inputs, labels, timeline = [], [], []
    names = sorted(sim.env.env.obj_body_id)
    object_index = {name: index + 1 for index, name in enumerate(names)}
    env, physics = sim.env.env, sim.env.sim
    geom_to_index = np.zeros(physics.model.ngeom, np.int16)
    for geom, name in env.model.geom_ids_to_instances.items():
        geom_to_index[geom] = object_index.get(name, 0)
    save(
        out / "evaluation_only/metadata.json",
        dict(
            object_index=object_index,
            goals=env.parsed_problem["goal_state"],
            target_ids=case["target_ids_evaluation_only"],
            part_specific_ground_truth_available=False,
            geometry_names=[
                dict(geom=physics.model.geom_id2name(g), instance=name)
                for g, name in env.model.geom_ids_to_instances.items()
                if name in case["target_ids_evaluation_only"]
            ],
        ),
    )

    def sample():
        before = float(physics.data.time)
        capture = sim.capture()
        segmentation = physics.render(
            width=640, height=640, camera_name="agentview", segmentation=True
        )[::-1]
        assert float(physics.data.time) == before
        ids = segmentation[:, :, 1]
        valid = (segmentation[:, :, 0] == 5) & (ids >= 0) & (ids < len(geom_to_index))
        mask = np.zeros(ids.shape, np.int16)
        mask[valid] = geom_to_index[ids[valid]]
        stem = f"f{sim.steps:05d}"
        image = f"inputs/{stem}.png"
        geometry = f"inputs/{stem}.npz"
        Image.fromarray(capture["rgb"]).save(out / image)
        np.savez_compressed(
            out / geometry,
            depth=capture["depth"].astype(np.float32),
            intrinsic=capture["intrinsic"],
            cam2world=capture["cam2world"],
        )
        np.savez_compressed(out / f"evaluation_only/{stem}_instances.npz", instances=mask)
        inputs.append(
            dict(
                sample_id=f"{case['case_id']}_{stem}",
                case_id=case["case_id"],
                step=sim.steps,
                simulation_time_s=before,
                image=image,
                geometry=geometry,
                pixel_sha256=hashlib.sha256(capture["rgb"].tobytes()).hexdigest(),
                image_sha256=digest(out / image),
                eef_world_m=sim.obs["robot0_eef_pos"].tolist(),
                gripper_qpos=sim.obs["robot0_gripper_qpos"].tolist(),
                camera="agentview",
                group=case["group"],
            )
        )
        labels.append(dict(sample_id=inputs[-1]["sample_id"], **timeline[-1]))
        report["sampled_frames"] += 1

    try:
        timeline.append(truth(sim))
        sample()
        for row in actions:
            sim.step(row["action"], row["owner"])
            assert sim.steps == row["step"]
            report["max_eef_error_m"] = max(
                report["max_eef_error_m"],
                float(np.linalg.norm(sim.obs["robot0_eef_pos"] - row["eef_world_m"])),
            )
            report["native_success_mismatches"] += sim.success != row["native_success"]
            timeline.append(truth(sim))
            if sim.steps % stride == 0 or sim.steps == len(actions):
                sample()
        report["steps"] = sim.steps
        report["verified"] = all(
            [
                report["initial_state_matches"],
                report["initial_pixels_match"],
                report["max_eef_error_m"] < 1e-6,
                report["native_success_mismatches"] == 0,
                sim.steps == len(actions),
            ]
        )
    finally:
        sim.close()
        for path, records in (
            (out / "inputs.jsonl", inputs),
            (out / "evaluation_only/labels.jsonl", labels),
            (out / "evaluation_only/timeline.jsonl", timeline),
        ):
            path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
        save(out / "replay_report.json", report)
    print(json.dumps(report), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sources = [
        ("single_direct", "A_task_fit_20261209_v1/control/direct", ["white_yellow_mug_1"]),
        ("single_center", "A_task_fit_20261209_v1/control/center", ["white_yellow_mug_1"]),
        ("single_part", "A_task_fit_20261209_v1/control/part", ["white_yellow_mug_1"]),
        (
            "multi_staged",
            "A_current_vision_sim_20261209_v1/mugs_staged",
            ["porcelain_mug_1", "white_yellow_mug_1"],
        ),
    ]
    cases = []
    for case_id, source, targets in sources:
        source = f"runs/{source}"
        config = json.loads((ROOT / source / "config.json").read_bytes())
        cases.append(
            dict(
                case_id=case_id,
                source=source,
                actions_sha256=digest(ROOT / source / "actions.jsonl"),
                config_sha256=digest(ROOT / source / "config.json"),
                group=f"{config['suite']}/task{config['task']}/all_routes_all_frames",
                target_ids_evaluation_only=targets,
            )
        )
    plan = dict(
        cases=cases,
        stride=5,
        camera="agentview",
        image_size=640,
        scope="Historical development diagnostics; no held-out split or new policy episodes",
        thresholds_fixed_before_predictions=dict(
            parent_confidence=0.35,
            stable_window_steps=10,
            visual_motion_max_m=0.015,
            eef_clearance_min_m=0.08,
            gripper_open_min_abs_qpos=0.025,
            truth_linear_speed_max_m_s=0.02,
            truth_angular_speed_max_rad_s=0.2,
        ),
        comparisons=["parent_temporal", "parent_and_part_temporal"],
        full_goal_requires_reference_relation_and_instance_identity=True,
        training_enabled=False,
    )
    save(args.out / "plan.json", plan)
    (args.out / "collector_source.py").write_bytes(Path(__file__).read_bytes())
    started = time.perf_counter()
    reports = [collect_case(case, args.out / case["case_id"], 5) for case in cases]
    save(
        args.out / "collection.json",
        dict(
            reports=reports,
            wall_s=time.perf_counter() - started,
            verified=all(row["verified"] for row in reports),
            frames=sum(row["sampled_frames"] for row in reports),
            model_calls=0,
            new_policy_episodes=0,
        ),
    )


if __name__ == "__main__":
    main()
