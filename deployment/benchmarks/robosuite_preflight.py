import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

TASKS = [
    dict(env="Lift", instruction="Lift the cube off the table.", targets=["cube"], skill="lift"),
    dict(
        env="Stack",
        instruction="Stack the red cube on the green cube.",
        targets=["red_cube"],
        skill="stack",
    ),
    dict(
        env="Door", instruction="Open the door using its handle.", targets=[], skill="door_contact"
    ),
    dict(
        env="PickPlaceMilk",
        instruction="Put the milk carton into its target bin.",
        targets=["milk_carton"],
        skill="bin_placement",
    ),
    dict(
        env="NutAssemblyRound",
        instruction="Place the round nut over its matching peg.",
        targets=["round_nut"],
        skill="nut_insertion",
    ),
    dict(
        env="ToolHang",
        instruction="Assemble the frame on the stand, then hang the tool on the frame.",
        targets=["frame", "tool"],
        skill="tool_assembly",
    ),
]


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def worker(task, seed, out):
    import numpy as np
    from PIL import Image

    os.environ["MUJOCO_GL"] = "wgl" if os.name == "nt" else "egl"
    os.environ["PYOPENGL_PLATFORM"] = "win32" if os.name == "nt" else "egl"
    import robosuite
    from robosuite.controllers import load_composite_controller_config
    from robosuite.utils.camera_utils import (
        get_camera_extrinsic_matrix,
        get_camera_intrinsic_matrix,
        get_real_depth_map,
    )

    env = None
    result = dict(env=task["env"], seed=seed, status="failed", model_calls=0)
    started = time.perf_counter()
    try:
        controller = load_composite_controller_config(controller="BASIC")
        controller["body_parts"]["right"]["type"] = "OSC_POSE"
        env = robosuite.make(
            task["env"],
            robots="Panda",
            controller_configs=controller,
            has_renderer=False,
            has_offscreen_renderer=True,
            use_camera_obs=True,
            camera_names=["agentview", "robot0_eye_in_hand"],
            camera_heights=256,
            camera_widths=256,
            camera_depths=True,
            use_object_obs=False,
            horizon=60,
            ignore_done=True,
            seed=seed,
        )
        obs = env.reset()
        reset_done = time.perf_counter()
        for _ in range(15):
            obs, _, _, _ = env.step([0, 0, 0, 0, 0, 0, -1])
        views = []
        for camera in ("agentview", "robot0_eye_in_hand"):
            before = float(env.sim.data.time)
            rgb, depth = env.sim.render(width=640, height=640, camera_name=camera, depth=True)
            if float(env.sim.data.time) != before:
                raise ValueError("Render advanced physics")
            rgb = np.ascontiguousarray(rgb[::-1])
            depth = get_real_depth_map(env.sim, depth[::-1]).astype(np.float32)
            if not np.isfinite(depth).all() or rgb.std() < 1:
                raise ValueError("Invalid image/depth")
            Image.fromarray(rgb).save(out / (camera + ".png"))
            np.savez_compressed(out / (camera + "_depth.npz"), depth_m=depth)
            geometry = dict(
                intrinsic_K=get_camera_intrinsic_matrix(env.sim, camera, 640, 640).tolist(),
                extrinsic_cam2world=get_camera_extrinsic_matrix(env.sim, camera).tolist(),
                eef_pos_world_m=obs["robot0_eef_pos"].tolist(),
                eef_quat_xyzw=obs["robot0_eef_quat"].tolist(),
                gripper_qpos=obs["robot0_gripper_qpos"].tolist(),
            )
            write(out / (camera + "_geometry.json"), geometry)
            views.append(
                dict(
                    camera=camera,
                    rgb=camera + ".png",
                    depth=camera + "_depth.npz",
                    geometry=camera + "_geometry.json",
                    pixel_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                    depth_finite=True,
                    std=float(rgb.std()),
                )
            )
        before = float(env.sim.data.time)
        action = [0.05, 0, 0, 0, 0, 0, -1]
        eef_before = obs["robot0_eef_pos"].copy()
        action_started = time.perf_counter()
        obs, _, _, _ = env.step(action)
        action_finished = time.perf_counter()
        objects = {obj.name: obj.__class__.__name__ for obj in env.model.mujoco_objects}
        write(
            out / "scoring_scene.json",
            dict(objects=objects, native_success=bool(env._check_success()), scoring_only=True),
        )
        write(
            out / "model_input.json",
            dict(
                instruction=task["instruction"],
                views=views,
                robot_state=geometry,
                schema="rua.robosuite.observation.v1",
            ),
        )
        result.update(
            status="passed",
            reset_s=reset_done - started,
            one_action_s=action_finished - action_started,
            executed_actions=1,
            settle_steps=15,
            action=action,
            simulation_delta_s=float(env.sim.data.time) - before,
            eef_delta_m=float(np.linalg.norm(obs["robot0_eef_pos"] - eef_before)),
            views=views,
            native_success=bool(env._check_success()),
            robosuite_version=robosuite.__version__,
        )
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if env is not None:
            env.close()
        result["wall_s"] = time.perf_counter() - started
        write(out / "result.json", result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--env")
    parser.add_argument("--seed", type=int, default=41)
    args = parser.parse_args()
    if os.name == "nt" and not sys.executable.isascii():
        parser.error("Use D:/RUA_Local/.venv/Scripts/python.exe")
    if args.env:
        worker(next(t for t in TASKS if t["env"] == args.env), args.seed, args.out)
        return
    args.out.mkdir(parents=True, exist_ok=False)
    write(
        args.out / "plan.json",
        dict(
            tasks=TASKS,
            seed=args.seed,
            family="robosuite_native",
            engine="MuJoCo/robosuite shared with LIBERO",
            scope=(
                "Six environment preflights, not official benchmark scores or robot task completion"
            ),
        ),
    )
    results = []
    for task in TASKS:
        out = args.out / task["env"]
        out.mkdir()
        command = [
            sys.executable,
            str(Path(__file__).absolute()),
            "--out",
            str(out.absolute()),
            "--env",
            task["env"],
            "--seed",
            str(args.seed),
        ]
        try:
            with (out / "worker.log").open("w", encoding="utf-8") as log:
                process = subprocess.run(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=180,
                    env={**os.environ, "PYTHONUTF8": "1"},
                )
            if not (out / "result.json").exists():
                write(
                    out / "result.json",
                    dict(env=task["env"], status="failed", exit_code=process.returncode),
                )
        except subprocess.TimeoutExpired:
            write(out / "result.json", dict(env=task["env"], status="failed", error="Timeout 180s"))
        result = json.loads((out / "result.json").read_text())
        results.append(result)
        write(args.out / "results.json", results)
        print(json.dumps(dict(env=task["env"], status=result["status"])), flush=True)


if __name__ == "__main__":
    main()
