import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[2]


class LocalSimulation:
    def __init__(self, suite_name, task, seed, max_steps, out):
        sys.path.insert(0, str(ROOT / "deployment"))
        from local_env import configure

        configure()
        import yaml

        config = out / "libero_config"
        config.mkdir()
        source = ROOT / "deployment/libero_config/config.yaml"
        (config / "config.yaml").write_text(
            yaml.safe_dump(yaml.safe_load(source.read_text())), encoding="utf-8"
        )
        os.environ["LIBERO_CONFIG_PATH"] = str(config)
        from liberopro.liberopro import benchmark
        from liberopro.liberopro.envs import OffScreenRenderEnv

        suite = benchmark.get_benchmark(suite_name)()
        self.task_language = suite.get_task(task).language
        self.out, self.max_steps, self.steps, self.success = out, max_steps, 0, False
        self.env = OffScreenRenderEnv(
            bddl_file_name=suite.get_task_bddl_file_path(task),
            camera_heights=256,
            camera_widths=256,
            camera_depths=True,
            horizon=max_steps + 16,
            ignore_done=True,
        )
        self.env.seed(seed)
        self.env.reset()
        states = suite.get_task_init_states(task)
        self.obs = self.env.set_init_state(states[seed % len(states)])
        for _ in range(15):
            self.obs, _, _, _ = self.env.step([0, 0, 0, 0, 0, 0, -1])
        self.controller = self.env.env.robots[0].composite_controller.part_controllers["right"]
        self.trajectory = []
        self.initial_digest = hashlib.sha256(
            self.vla_observation()["main_images"].tobytes()
        ).hexdigest()
        Image.fromarray(self.vla_observation()["main_images"]).save(out / "initial_vla.png")
        self.initial_state = self.vla_observation()["states"].tolist()

    def vla_observation(self):
        from rlinf.envs.libero.utils import get_libero_image, get_libero_wrist_image, quat2axisangle

        return dict(
            main_images=np.ascontiguousarray(get_libero_image(self.obs)),
            wrist_images=np.ascontiguousarray(get_libero_wrist_image(self.obs)),
            states=np.r_[
                self.obs["robot0_eef_pos"],
                quat2axisangle(self.obs["robot0_eef_quat"].copy()),
                self.obs["robot0_gripper_qpos"],
            ].astype(np.float32),
            task_descriptions=self.task_language,
        )

    def capture(self):
        from robosuite.utils.camera_utils import (
            get_camera_extrinsic_matrix,
            get_camera_intrinsic_matrix,
            get_real_depth_map,
        )

        captured = time.monotonic()
        rgb, depth = self.env.sim.render(width=640, height=640, camera_name="agentview", depth=True)
        rgb = np.ascontiguousarray(rgb[::-1])
        depth = get_real_depth_map(self.env.sim, depth[::-1])
        return dict(
            rgb=rgb,
            depth=depth,
            captured_s=captured,
            intrinsic=get_camera_intrinsic_matrix(self.env.sim, "agentview", 640, 640),
            cam2world=get_camera_extrinsic_matrix(self.env.sim, "agentview"),
            eef_world_m=np.array(self.obs["robot0_eef_pos"]),
            frame_id=self.steps,
        )

    def step(self, action, owner):
        if self.steps >= self.max_steps or self.success:
            return
        action = np.asarray(action, dtype=float)
        if action.shape != (7,) or not np.isfinite(action).all():
            raise ValueError("Invalid VLA/controller action")
        self.obs, _, _, _ = self.env.step(action)
        self.steps += 1
        self.success = self.success or bool(self.env.check_success())
        self.trajectory.append(
            dict(
                step=self.steps,
                owner=owner,
                action=action.tolist(),
                eef_world_m=self.obs["robot0_eef_pos"].tolist(),
                native_success=self.success,
            )
        )

    def approach(self, waypoint, steps=8):
        started = time.monotonic()
        target = np.asarray(waypoint)
        count = 0
        for _ in range(steps):
            if self.steps >= self.max_steps or self.success:
                break
            delta = target - self.obs["robot0_eef_pos"]
            if np.linalg.norm(delta) < 0.006:
                break
            world_delta = np.clip(delta, -0.012, 0.012)
            local_delta = (
                self.controller.origin_ori.T @ world_delta
                if self.controller.input_ref_frame == "base"
                else world_delta
            )
            scale = (np.array(self.controller.output_max) - self.controller.output_min)[:3] / 2
            self.step(np.r_[np.clip(local_delta / scale, -1, 1), [0, 0, 0, -1]], "perception")
            count += 1
        return dict(steps=count, elapsed_s=time.monotonic() - started)

    def close(self):
        (self.out / "actions.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in self.trajectory)
        )
        observation = self.vla_observation()
        Image.fromarray(observation["main_images"]).save(self.out / "final_vla.png")
        Image.fromarray(observation["wrist_images"]).save(self.out / "final_wrist.png")
        self.env.close()
