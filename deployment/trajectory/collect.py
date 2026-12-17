import argparse
import hashlib
import importlib.metadata
import json
import os
import random
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from labels_v2 import labeller_for
from scipy.spatial.transform import Rotation

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
DEPLOYMENT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(DEPLOYMENT))
sys.path.insert(0, str(DEPLOYMENT / "perception"))
from collect import capture  # noqa: E402
from dataset import split_for, validate_groups, write_json, write_jsonl  # noqa: E402
from local_env import configure  # noqa: E402


class Recorder:
    def __init__(
        self,
        env,
        obs,
        target,
        out,
        episode,
        group,
        size,
        stride,
        max_steps,
        annotation_version="v2",
        capture_all_objects=False,
    ):
        self.env, self.obs, self.target = env, obs, target
        self.out, self.episode, self.group = out, episode, group
        self.size, self.stride, self.max_steps = size, stride, max_steps
        self.capture_all_objects = capture_all_objects
        self.rows, self.timeline, self.stages, self.perturbations = [], [], [], []
        self.step_id = 0
        self.labeller = labeller_for(annotation_version)
        self.robot = env.env.robots[0]
        self.gripper = self.robot.gripper["right"]
        self.controller = self.robot.composite_controller.part_controllers["right"]
        self.target_model = env.env.objects_dict[target]
        self.target_geoms = {env.sim.model.geom_name2id(g) for g in self.target_model.contact_geoms}
        self.left_pads = {
            env.sim.model.geom_name2id(g) for g in self.gripper.important_geoms["left_fingerpad"]
        }
        self.right_pads = {
            env.sim.model.geom_name2id(g) for g in self.gripper.important_geoms["right_fingerpad"]
        }
        self.robot_geoms = set()
        for geom, instance in env.env.model.geom_ids_to_instances.items():
            if instance.startswith(("Panda", "RethinkMount")):
                self.robot_geoms.add(geom)
        self.truth_handle = (out / "truth.jsonl").open("w", encoding="utf-8")
        self.input_handle = (out / "robot_stream.jsonl").open("w", encoding="utf-8")

    def close(self):
        self.truth_handle.close()
        self.input_handle.close()
        write_jsonl(self.out / "manifest.jsonl", self.rows)
        write_json(self.out / "stages.json", self.stages)
        write_json(self.out / "perturbations.json", self.perturbations)

    def contacts(self):
        import mujoco

        result = []
        sim = self.env.sim
        for index in range(sim.data.ncon):
            contact = sim.data.contact[index]
            a, b = int(contact.geom1), int(contact.geom2)
            if (a in self.target_geoms) == (b in self.target_geoms):
                continue
            other = b if a in self.target_geoms else a
            force = np.zeros(6)
            mujoco.mj_contactForce(sim.model._model, sim.data._data, index, force)
            active = bool(contact.efc_address >= 0 and force[0] > 0.001)
            normal = np.asarray(contact.frame)[:3]
            target_normal = normal if b in self.target_geoms else -normal
            support = bool(active and other not in self.robot_geoms and target_normal[2] > 0.5)
            result.append(
                dict(
                    target_geom=a if a in self.target_geoms else b,
                    other_geom=other,
                    other_name=sim.model.geom_id2name(other),
                    other_instance=self.env.env.model.geom_ids_to_instances.get(other),
                    distance_m=float(contact.dist),
                    normal_force_n=float(force[0]),
                    contact_position_world_m=np.asarray(contact.pos).tolist(),
                    normal_into_target=target_normal.tolist(),
                    active=active,
                    left_pad=other in self.left_pads,
                    right_pad=other in self.right_pads,
                    support=support,
                )
            )
        return result

    def record(self, action=None, stage="initial", force_image=False):
        sim = self.env.sim
        body_id = self.env.env.obj_body_id[self.target]
        position = np.array(sim.data.body_xpos[body_id])
        eef = np.asarray(self.obs["robot0_eef_pos"])
        quat = np.asarray(self.obs["robot0_eef_quat"])
        contacts = self.contacts()
        truth = dict(
            schema="rua.trajectory.truth.v1",
            episode_id=self.episode,
            target_id=self.target,
            control_step=self.step_id,
            simulation_time_s=float(sim.data.time),
            object_position_world_m=position.tolist(),
            object_quaternion_wxyz=np.asarray(sim.data.body_xquat[body_id]).tolist(),
            object_linear_velocity_m_s=sim.data.get_body_xvelp(
                self.target_model.root_body
            ).tolist(),
            object_angular_velocity_rad_s=sim.data.get_body_xvelr(
                self.target_model.root_body
            ).tolist(),
            relative_to_eef_m=Rotation.from_quat(quat).inv().apply(position - eef).tolist(),
            contacts=contacts,
            left_finger_contact=any(c["active"] and c["left_pad"] for c in contacts),
            right_finger_contact=any(c["active"] and c["right_pad"] for c in contacts),
            support_contact=any(c["support"] for c in contacts),
            native_success=bool(self.env.check_success()),
        )
        temporal = self.labeller.update(truth)
        truth["temporal"] = temporal
        truth["collection_stage"] = stage
        self.truth_handle.write(json.dumps(truth) + "\n")
        self.truth_handle.flush()
        self.timeline.append(truth)
        self.input_handle.write(
            json.dumps(
                dict(
                    schema="rua.trajectory.robot.v1",
                    episode_id=self.episode,
                    control_step=self.step_id,
                    simulation_time_s=float(sim.data.time),
                    captured_at_utc=datetime.now(timezone.utc).isoformat(),
                    eef_position_world_m=eef.tolist(),
                    eef_quaternion_xyzw=quat.tolist(),
                    gripper_qpos=np.asarray(self.obs["robot0_gripper_qpos"]).tolist(),
                    preceding_action=None if action is None else np.asarray(action).tolist(),
                )
            )
            + "\n"
        )
        self.input_handle.flush()
        if force_image or self.step_id % self.stride == 0 or temporal["events"]:
            for camera in ("agentview", "robot0_eye_in_hand"):
                captured = capture(
                    self.env,
                    self.obs,
                    camera,
                    self.size,
                    self.out,
                    self.episode,
                    self.group,
                    sorted(self.env.env.objects_dict)
                    if self.capture_all_objects
                    else [self.target],
                    self.step_id,
                )
                for sample in captured:
                    if sample["input"]["target_id"] != self.target:
                        continue
                    path = self.out / sample["annotation"]
                    label = json.loads(path.read_text())
                    label["temporal"] = temporal
                    label["truth_control_step"] = self.step_id
                    label["temporal_state"] = temporal["state"]
                    write_json(path, label)
                self.rows.extend(captured)
        if temporal["events"]:
            print(
                json.dumps(
                    dict(
                        step=self.step_id,
                        stage=stage,
                        state=temporal["state"],
                        events=temporal["events"],
                    )
                ),
                flush=True,
            )
        return truth

    def step(self, action, stage):
        if self.step_id >= self.max_steps:
            raise RuntimeError("Declared control-step budget exhausted")
        self.obs, _, done, _ = self.env.step(action)
        self.step_id += 1
        return self.record(action, stage), bool(done)

    def wait(self, steps, gripper, stage):
        for _ in range(steps):
            self.step([0, 0, 0, 0, 0, 0, gripper], stage)

    def move(self, xyz, gripper, stage, max_steps=65, clip=0.008, tol=0.004):
        target = np.asarray(xyz, dtype=float)
        start = self.step_id
        for _ in range(max_steps):
            delta = target - np.asarray(self.obs["robot0_eef_pos"])
            if np.linalg.norm(delta) <= tol:
                break
            world_delta = np.clip(delta, -clip, clip)
            local_delta = (
                self.controller.origin_ori.T @ world_delta
                if self.controller.input_ref_frame == "base"
                else world_delta
            )
            scale = (np.array(self.controller.output_max) - self.controller.output_min)[:3] / 2
            action = np.r_[np.clip(local_delta / scale, -1, 1), [0, 0, 0, gripper]]
            self.step(action, stage)
        result = dict(
            stage=stage,
            start_step=start,
            end_step=self.step_id,
            target_xyz_m=target.tolist(),
            final_xyz_m=np.asarray(self.obs["robot0_eef_pos"]).tolist(),
            distance_m=float(np.linalg.norm(target - self.obs["robot0_eef_pos"])),
        )
        result["reached"] = result["distance_m"] <= tol
        self.stages.append(result)
        print(json.dumps(result), flush=True)
        return result


def run_script(recorder, scenario, grasp_z_offset):
    recorder.record(force_image=True)
    recorder.wait(8, -1, "supported_baseline")
    body = recorder.env.env.obj_body_id[recorder.target]
    centre = np.array(recorder.env.sim.data.body_xpos[body])
    grasp_xy = centre[:2] + (np.array([0.09, 0]) if scenario == "miss" else 0)
    grasp_z = centre[2] + grasp_z_offset
    recorder.move([*grasp_xy, grasp_z + 0.14], -1, "approach", clip=0.012)
    recorder.move([*grasp_xy, grasp_z], -1, "descend", clip=0.008, max_steps=190)
    recorder.wait(15, 1, "close_attempt")
    recorder.move([*grasp_xy, grasp_z + 0.16], 1, "lift_attempt", clip=0.008, max_steps=160)
    recorder.wait(12, 1, "hold_attempt")
    if scenario == "place_in_basket":
        basket = recorder.env.env.obj_body_id["basket_1"]
        destination = np.array(recorder.env.sim.data.body_xpos[basket])
        altitude = max(grasp_z + 0.28, destination[2] + 0.27)
        current = np.asarray(recorder.obs["robot0_eef_pos"])
        recorder.move([*current[:2], altitude], 1, "clear_obstacles", max_steps=110, clip=0.012)
        recorder.move(
            [*destination[:2], altitude], 1, "above_receptacle", max_steps=200, clip=0.012
        )
        recorder.move(
            [*destination[:2], destination[2] + 0.18],
            1,
            "lower_into_receptacle",
            max_steps=150,
            clip=0.006,
        )
        recorder.wait(35, -1, "release_in_receptacle")
        recorder.move([*destination[:2], altitude], -1, "retreat", max_steps=130, clip=0.01)
        recorder.wait(15, -1, "settle_after_placement")
        return
    lifted_eef = np.asarray(recorder.obs["robot0_eef_pos"])
    recorder.move(lifted_eef + [0, 0.08, 0], 1, "transport_attempt", clip=0.006)
    recorder.wait(10, 1, "hold_after_transport")
    if scenario == "low_friction_drop":
        changed = []
        for geom in sorted(recorder.target_geoms | recorder.left_pads | recorder.right_pads):
            before = recorder.env.sim.model.geom_friction[geom].copy()
            recorder.env.sim.model.geom_friction[geom] = before * 0.0005
            changed.append(
                dict(geom_id=geom, before=before.tolist(), after=(before * 0.0005).tolist())
            )
        recorder.perturbations.append(
            dict(
                at_control_step=recorder.step_id,
                type="friction_scale",
                factor=0.0005,
                geoms=changed,
                purpose="Physical slip negative; no pose or labels overwritten",
            )
        )
        recorder.wait(40, 1, "closed_gripper_low_friction")
    recorder.wait(35, -1, "intentional_release")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--target", default="alphabet_soup_1")
    parser.add_argument(
        "--scenario",
        choices=["grasp_release", "miss", "low_friction_drop", "place_in_basket"],
        default="grasp_release",
    )
    parser.add_argument("--grasp-z-offset", type=float, default=0.01)
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--stride", type=int, default=5)
    parser.add_argument("--max-steps", type=int, default=650)
    parser.add_argument("--annotation-version", choices=["v1", "v2"], default="v2")
    parser.add_argument("--capture-all-objects", action="store_true")
    parser.add_argument("--layout-seed", type=int)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.size < 2 or args.stride < 1 or args.max_steps < 1:
        parser.error("Invalid capture size, stride or control-step budget")
    configure()
    from liberopro.liberopro import benchmark
    from liberopro.liberopro.envs import OffScreenRenderEnv

    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    for folder in ("inputs", "labels", "previews"):
        (out / folder).mkdir()
    write_json(out / "config.json", {**vars(args), "out": str(out)})
    np.random.seed(args.seed)
    random.seed(args.seed)
    suite = benchmark.get_benchmark(args.suite)()
    bddl = Path(suite.get_task_bddl_file_path(args.task))
    group = args.suite + "/bddl:" + hashlib.sha256(bddl.read_bytes()).hexdigest()
    episode = f"{args.suite}_t{args.task}_s{args.seed}_{args.scenario}"
    result = dict(
        status="starting",
        episode_id=episode,
        split_group=group,
        split=split_for(group),
        scope="Truth-guided scripted data collection, not an evaluated perception policy",
        truth_in_script_controller=True,
        truth_in_model_requests=False,
        annotation_quality="unreviewed_simulator_heuristic",
        training_ready=False,
        annotation_version=args.annotation_version,
    )
    env, recorder = None, None
    start = time.perf_counter()
    try:
        env = OffScreenRenderEnv(
            bddl_file_name=str(bddl),
            camera_heights=256,
            camera_widths=256,
            camera_depths=True,
            horizon=args.max_steps + 16,
            ignore_done=True,
        )
        env.seed(args.seed)
        env.reset()
        states = suite.get_task_init_states(args.task)
        obs = env.set_init_state(states[args.seed % len(states)])
        if args.layout_seed is not None:
            from layout import perturb_layout

            layout = perturb_layout(env, args.layout_seed)
            write_json(out / "layout.json", layout)
            result["layout_variation"] = layout["scope"]
        for _ in range(15):
            obs, _, _, _ = env.step([0, 0, 0, 0, 0, 0, -1])
        if args.layout_seed is not None:
            write_json(
                out / "layout_settled.json",
                {
                    name: env.sim.data.body_xpos[body].tolist()
                    for name, body in env.env.obj_body_id.items()
                },
            )
        if args.target not in env.env.objects_dict:
            raise ValueError(f"Target {args.target} not in scene: {sorted(env.env.objects_dict)}")
        recorder = Recorder(
            env,
            obs,
            args.target,
            out,
            episode,
            group,
            args.size,
            args.stride,
            args.max_steps,
            args.annotation_version,
            args.capture_all_objects,
        )
        run_script(recorder, args.scenario, args.grasp_z_offset)
        validate_groups(recorder.rows)
        result.update(
            status="passed",
            control_steps=recorder.step_id,
            truth_records=len(recorder.timeline),
            image_queries=len(recorder.rows),
            temporal_states=dict(Counter(t["temporal"]["state"] for t in recorder.timeline)),
            events=dict(Counter(e for t in recorder.timeline for e in t["temporal"]["events"])),
            native_success=bool(env.check_success()),
            control_frequency_hz=20,
            capture_stride_control_steps=args.stride,
            capture_simulated_hz=20 / args.stride,
            controller_reference_frame=recorder.controller.input_ref_frame,
            controller_origin_orientation=recorder.controller.origin_ori.tolist(),
            versions={p: importlib.metadata.version(p) for p in ("mujoco", "robosuite")},
        )
    except Exception as exc:
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        if recorder is not None:
            recorder.close()
        if env is not None:
            env.close()
        result["wall_s"] = time.perf_counter() - start
        result["collector_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        result["labeller_sha256"] = hashlib.sha256(
            (
                DEPLOYMENT
                / (
                    "trajectory/labels_v2.py"
                    if args.annotation_version == "v2"
                    else "trajectory/labels.py"
                )
            ).read_bytes()
        ).hexdigest()
        write_json(out / "result.json", result)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
