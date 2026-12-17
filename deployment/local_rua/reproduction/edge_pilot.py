import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image

ROOT = Path(os.environ.get("RUA_LOCAL_ROOT", "D:/RUA_Local"))
sys.path[:0] = [str(ROOT / "deployment/hybrid"), str(ROOT / "deployment")]
from local_env import configure  # noqa: E402

configure()
import robosuite.models  # noqa: E402
from onnx_locator import OnnxLocator  # noqa: E402
from simulation import LocalSimulation  # noqa: E402

robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")


def save(path, value):
    path.write_text(json.dumps(value, indent=2, default=lambda x: x.tolist()), encoding="utf-8")


class Pilot:
    def __init__(self, args):
        self.args, self.out = args, args.out.absolute()
        self.out.mkdir(parents=True, exist_ok=False)
        self.sim = LocalSimulation(args.suite, args.task, args.seed, 1000, self.out)
        self.env = self.sim.env.env
        self.started = time.monotonic()
        self.events, self.actions = [], []
        self.video = imageio.get_writer(str(self.out / "episode.mp4"), fps=10)
        self.locator = None

    def position(self, name):
        return self.env.sim.data.body_xpos[self.env.obj_body_id[name]].copy()

    def step(self, action):
        if self.sim.steps >= 1000 or time.monotonic() - self.started >= 600:
            raise RuntimeError("execution_budget")
        self.sim.obs, _, _, _ = self.sim.env.step(action)
        self.sim.steps += 1
        self.actions.append({"step": self.sim.steps, "action": np.asarray(action).tolist()})
        if self.sim.steps % 2 == 0:
            self.video.append_data(self.sim.vla_observation()["main_images"])

    def wait(self, n, grip):
        for _ in range(n):
            self.step([0, 0, 0, 0, 0, 0, grip])

    def move(self, point, grip=-1, limit=120):
        ctrl = self.sim.controller
        for _ in range(limit):
            delta = np.asarray(point) - self.sim.obs["robot0_eef_pos"]
            if np.linalg.norm(delta) < 0.006:
                return
            local = np.clip(delta, -0.012, 0.012)
            if ctrl.input_ref_frame == "base":
                local = ctrl.origin_ori.T @ local
            scale = (np.array(ctrl.output_max) - ctrl.output_min)[:3] / 2
            self.step(np.r_[np.clip(local / scale, -1, 1), [0, 0, 0, grip]])
        self.events.append(
            {
                "type": "unreached",
                "target": list(point),
                "eef": self.sim.obs["robot0_eef_pos"].tolist(),
                "distance": float(
                    np.linalg.norm(np.asarray(point) - self.sim.obs["robot0_eef_pos"])
                ),
            }
        )
        raise RuntimeError("waypoint_unreached")

    def observe(self, category):
        capture = self.sim.capture()
        if self.locator is None:
            self.locator = OnnxLocator(
                ROOT / "runs/A_hybrid_20261204_onnx/locator.onnx",
                "753de00d50f3b4475ac91e66b76d6aea8df9ad3236ffa7d6c12b471829394dbb",
                ROOT / "runs/A_hybrid_20261204_ort_deps",
            )
        result = self.locator.observe(capture["rgb"], str(self.sim.steps), capture["captured_s"])
        save(self.out / f"observe_{len(self.events):03d}.json", result)
        Image.fromarray(capture["rgb"]).save(self.out / f"observe_{len(self.events):03d}.png")
        detections = [
            d for d in result["detections"] if d["category"] == category and d["confidence"] >= 0.35
        ]
        if len(detections) != 1:
            raise RuntimeError(f"visual_unknown:{category}:{len(detections)}")
        x, y = detections[0]["anchor_xy"]
        ray = np.linalg.solve(capture["intrinsic"], [x, y, 1]) * capture["depth"][y, x]
        point = (capture["cam2world"] @ np.r_[ray, 1])[:3]
        self.events.append(
            {
                "type": "observe",
                "category": category,
                "point": point.tolist(),
                "step": self.sim.steps,
            }
        )
        return point

    def preflight(self):
        model = self.env.sim.model
        geoms = []
        for i in range(model.ngeom):
            name = model.geom_id2name(i)
            body = model.body_id2name(model.geom_bodyid[i])
            if (name and ("table" in name or "floor" in name)) or (body and "table" in body):
                rotation = self.env.sim.data.geom_xmat[i].reshape(3, 3)
                geoms.append(
                    {
                        "id": i,
                        "name": name,
                        "body": body,
                        "type": int(model.geom_type[i]),
                        "position": self.env.sim.data.geom_xpos[i],
                        "size": model.geom_size[i],
                        "world_half_extent": np.abs(rotation) @ model.geom_size[i],
                    }
                )
        save(
            self.out / "preflight.json",
            {
                "instruction": self.sim.task_language,
                "objects_scorer_only": {n: self.position(n) for n in self.env.obj_body_id},
                "table_geoms": geoms,
                "initial_native_success": bool(self.sim.env.check_success()),
                "robot_state": self.sim.vla_observation()["states"],
            },
        )
        for category in self.args.categories.split(","):
            try:
                self.observe(category)
            except Exception as exc:
                self.events.append({"error": str(exc)})

    def oracle_grasp(self):
        model, data = self.env.sim.model, self.env.sim.data
        table = []
        for i in range(model.ngeom):
            body = model.body_id2name(model.geom_bodyid[i])
            extent = np.abs(data.geom_xmat[i].reshape(3, 3)) @ model.geom_size[i]
            if (
                body
                and "table" in body
                and model.geom_type[i] == 6
                and extent[2] < 0.06
                and min(extent[:2]) > 0.3
            ):
                table.append((i, data.geom_xpos[i].copy(), extent))
        if len(table) != 1:
            raise RuntimeError(f"table_surface_unresolved:{len(table)}")
        i, centre, extent = table[0]
        name = "white_yellow_mug_1"
        obj = self.env.objects_dict[name]
        joint = obj.joints[0]
        qpos = data.get_joint_qpos(joint).copy()
        if self.args.inset is not None:
            qpos[0] = centre[0] - extent[0] + self.args.inset
            data.set_joint_qpos(joint, qpos)
            data.set_joint_qvel(joint, np.zeros(6))
            self.env.sim.forward()
        for _ in range(20):
            self.sim.obs, _, _, _ = self.sim.env.step([0, 0, 0, 0, 0, 0, -1])
        capture = self.sim.capture()
        Image.fromarray(capture["rgb"]).save(self.out / "apparatus.png")
        save(
            self.out / "apparatus.json",
            {
                "table_geom_id": i,
                "table_centre": centre,
                "half_extent": extent,
                "inset": self.args.inset,
                "target_scorer": self.position(name),
                "pixel_sha256": hashlib.sha256(capture["rgb"].tobytes()).hexdigest(),
            },
        )
        for attempt in range(3):
            initial = self.position(name)
            self.move([initial[0], initial[1], initial[2] + 0.20])
            self.move([initial[0], initial[1], initial[2] + 0.015])
            self.wait(15, 1)
            self.move([initial[0], initial[1], initial[2] + 0.17], 1)
            self.wait(10, 1)
            lifted = float(self.position(name)[2] - initial[2])
            self.events.append(
                {
                    "type": "oracle_grasp",
                    "attempt": attempt,
                    "lift_m": lifted,
                    "held_height_diagnostic": lifted > 0.08,
                }
            )
            if lifted > 0.08:
                return
            self.wait(10, -1)

    def run(self):
        result = {
            "mode": self.args.mode,
            "seed": self.args.seed,
            "policy_reads_object_truth": False,
        }
        try:
            if self.args.mode == "oracle_grasp":
                result["policy_reads_object_truth"] = True
                self.oracle_grasp()
                result["status"] = "physical_diagnostic_complete"
            else:
                self.preflight()
                result["status"] = "preflight_complete"
        except Exception as exc:
            result.update(status="error", error=repr(exc))
        finally:
            result.update(
                steps=self.sim.steps, wall_s=time.monotonic() - self.started, events=self.events
            )
            result["final_native_success_scorer_only"] = bool(self.sim.env.check_success())
            Image.fromarray(self.sim.capture()["rgb"]).save(self.out / "final.png")
            (self.out / "source.py").write_bytes(Path(__file__).read_bytes())
            save(self.out / "result.json", result)
            save(self.out / "actions.json", self.actions)
            self.video.close()
            self.sim.env.close()
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", default="preflight")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--categories", default="alphabet_soup,basket")
    parser.add_argument("--inset", type=float)
    Pilot(parser.parse_args()).run()
