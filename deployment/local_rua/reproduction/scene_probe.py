import argparse
import hashlib
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path

ROOT = Path("D:/RUA_Local")


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", required=True)
    parser.add_argument("--task", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    env = None
    result = dict(suite=args.suite, task=args.task, status="starting", frames=[], failures=[])
    try:
        os.environ.update(
            RUA_LOCAL_ROOT=str(ROOT),
            MUJOCO_GL="wgl",
            PYOPENGL_PLATFORM="win32",
            CUDA_VISIBLE_DEVICES="",
            OMP_NUM_THREADS="4",
        )
        sys.path[:0] = [str(ROOT / "src"), str(ROOT / "external/LIBERO-PRO")]
        import yaml

        package = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
        config = args.out / "libero_config"
        config.mkdir()
        (config / "config.yaml").write_text(
            yaml.safe_dump(
                dict(
                    benchmark_root=package.as_posix(),
                    bddl_files=(package / "bddl_files").as_posix(),
                    init_states=(package / "init_files").as_posix(),
                    assets=(package / "assets").as_posix(),
                    datasets=(ROOT / "deployment/datasets").as_posix(),
                )
            ),
            encoding="utf-8",
        )
        os.environ["LIBERO_CONFIG_PATH"] = str(config)
        import numpy as np
        import robosuite.models
        from liberopro.liberopro import benchmark
        from liberopro.liberopro.envs import OffScreenRenderEnv
        from PIL import Image
        from robosuite.utils.camera_utils import (
            get_camera_extrinsic_matrix,
            get_camera_intrinsic_matrix,
            get_real_depth_map,
        )

        robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
        suite = benchmark.get_benchmark(args.suite)()
        states = suite.get_task_init_states(args.task)
        bddl = Path(suite.get_task_bddl_file_path(args.task))
        result.update(
            available_initial_states=len(states),
            language=suite.get_task(args.task).language,
            bddl_sha256=sha(bddl),
            seed=0,
            initialization_steps_per_frame=15,
            policy_control_steps=0,
            model_calls=0,
            renderer_device="Windows WGL default graphics adapter; not CUDA inference",
        )
        schedule = [(index, False) for index in [0, 1, 2] if index < len(states)] + [(0, True)]
        for index, repeat in schedule:
            stem = f"init{index:03d}" + ("_repeat" if repeat else "")
            folder = args.out / stem
            folder.mkdir()
            (folder / "inputs").mkdir()
            (folder / "evaluation_only").mkdir()
            frame_started = time.monotonic()
            try:
                random.seed(0)
                np.random.seed(0)
                if env is not None:
                    env.close()
                    env = None
                env = OffScreenRenderEnv(
                    bddl_file_name=str(bddl),
                    camera_heights=256,
                    camera_widths=256,
                    camera_depths=True,
                    horizon=64,
                    ignore_done=True,
                    render_gpu_device_id=0,
                )
                env.seed(0)
                env.reset()
                obs = env.set_init_state(states[index])
                goals = env.env.parsed_problem["goal_state"]
                raw_goal_values = [bool(env.env._eval_predicate(g)) for g in goals]
                for _ in range(15):
                    obs, _, _, _ = env.step([0, 0, 0, 0, 0, 0, -1])
                sim = env.sim
                before = float(sim.data.time)
                rgb, depth = sim.render(width=640, height=640, camera_name="agentview", depth=True)
                rgb = np.ascontiguousarray(rgb[::-1])
                depth = get_real_depth_map(sim, depth[::-1])
                pixel_digest = hashlib.sha256(rgb.tobytes()).hexdigest()
                sample_id = f"{args.suite}_t{args.task}_{stem}"
                Image.fromarray(rgb).save(folder / "inputs/rgb.png")
                np.savez_compressed(
                    folder / "inputs/geometry.npz",
                    depth=depth.astype(np.float32),
                    intrinsic=get_camera_intrinsic_matrix(sim, "agentview", 640, 640),
                    cam2world=get_camera_extrinsic_matrix(sim, "agentview"),
                    sample_id=np.array(sample_id),
                    step=np.array(0),
                    camera=np.array("agentview"),
                    pixel_sha256=np.array(pixel_digest),
                )
                raw = np.ascontiguousarray(
                    sim.render(width=640, height=640, camera_name="agentview", segmentation=True)[
                        ::-1
                    ]
                )
                np.save(folder / "evaluation_only/segmentation.npy", raw)
                np.save(folder / "evaluation_only/settled_state.npy", sim.get_state().flatten())
                objects = {
                    name: dict(
                        position_m=sim.data.body_xpos[body].tolist(),
                        quaternion_wxyz=sim.data.body_xquat[body].tolist(),
                    )
                    for name, body in env.env.obj_body_id.items()
                }
                save(
                    folder / "evaluation_only/truth.json",
                    dict(
                        evaluation_only=True,
                        object_poses=objects,
                        goals=goals,
                        raw_goal_values=raw_goal_values,
                        settled_goal_values=[bool(env.env._eval_predicate(g)) for g in goals],
                        settled_native_success=bool(env.check_success()),
                        simulation_time_s=before,
                        rendering_did_not_advance_time=float(sim.data.time) == before,
                    ),
                )
                manifest = dict(
                    sample_id=sample_id,
                    step=0,
                    camera="agentview",
                    rgb="inputs/rgb.png",
                    geometry="inputs/geometry.npz",
                    pixel_sha256=pixel_digest,
                    rgb_sha256=sha(folder / "inputs/rgb.png"),
                    geometry_sha256=sha(folder / "inputs/geometry.npz"),
                    eef_world_m=np.asarray(obs["robot0_eef_pos"]).tolist(),
                    gripper_qpos=np.asarray(obs["robot0_gripper_qpos"]).tolist(),
                )
                save(folder / "input.json", manifest)
                result["frames"].append(
                    dict(
                        initial_index=index,
                        repeat=repeat,
                        directory=stem,
                        input_manifest_sha256=sha(folder / "input.json"),
                        pixel_sha256=pixel_digest,
                        initial_vector_sha256=hashlib.sha256(
                            np.asarray(states[index]).tobytes()
                        ).hexdigest(),
                        elapsed_s=time.monotonic() - frame_started,
                        status="rendered",
                    )
                )
                print(f"FRAME_OK {args.suite} {args.task} {stem}", flush=True)
            except Exception:
                (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
                result["failures"].append(dict(initial_index=index, repeat=repeat, directory=stem))
        result["status"] = "completed" if not result["failures"] else "completed_with_failures"
    except Exception:
        result["status"] = "error"
        (args.out / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        if env is not None:
            env.close()
        result["elapsed_s"] = time.monotonic() - started
        save(args.out / "result.json", result)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
