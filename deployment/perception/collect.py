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
from dataset import (
    absent_target,
    mask_geometry,
    pixel_hash,
    split_for,
    validate_groups,
    write_json,
    write_jsonl,
)
from PIL import Image, ImageDraw

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
sys.path.insert(0, str(Path(__file__).absolute().parents[1]))
from local_env import ROOT, configure  # noqa: E402


def capture(env, obs, camera, size, out, episode, group, target_ids, frame_id=0):
    from robosuite.utils.camera_utils import (
        get_camera_extrinsic_matrix,
        get_camera_intrinsic_matrix,
        get_real_depth_map,
    )

    frame = f"{episode}_{camera}_f{frame_id:06d}"
    sim = env.sim
    sim_time_before = float(sim.data.time)
    rgb, depth = sim.render(width=size, height=size, camera_name=camera, depth=True)
    segments = sim.render(width=size, height=size, camera_name=camera, segmentation=True)
    if float(sim.data.time) != sim_time_before:
        raise RuntimeError("Rendering advanced physics; frame alignment is invalid")
    rgb = np.ascontiguousarray(rgb[::-1])
    geom_type = segments[::-1, :, 0]
    geom_ids = segments[::-1, :, 1]
    depth = get_real_depth_map(sim, depth[::-1]).astype(np.float32)
    image_path = f"inputs/{frame}.png"
    Image.fromarray(rgb).save(out / image_path)
    np.savez_compressed(out / f"inputs/{frame}_depth.npz", depth_m=depth)
    calibration = dict(
        intrinsic_K=get_camera_intrinsic_matrix(sim, camera, size, size).tolist(),
        extrinsic_cam2world=get_camera_extrinsic_matrix(sim, camera).tolist(),
    )
    robot_state = dict(
        eef_pos_world_m=np.asarray(obs["robot0_eef_pos"]).tolist(),
        eef_quat_xyzw=np.asarray(obs["robot0_eef_quat"]).tolist(),
        gripper_qpos=np.asarray(obs["robot0_gripper_qpos"]).tolist(),
    )
    write_json(out / f"inputs/{frame}_geometry.json", {**calibration, **robot_state})
    mapping = env.env.model.geom_ids_to_instances
    truth_index = np.full(geom_ids.shape, "", dtype=object)
    for geom in np.unique(geom_ids[geom_type == 5]):
        truth_index[(geom_ids == geom) & (geom_type == 5)] = mapping.get(int(geom), "")
    preview = Image.fromarray(rgb)
    draw = ImageDraw.Draw(preview)
    records = []
    for target in target_ids:
        exists = target in env.env.objects_dict or target in env.env.fixtures_dict
        mask = truth_index == target
        box, anchor = mask_geometry(mask)
        annotation_path = f"labels/{frame}_{target}.json"
        mask_path = f"labels/{frame}_{target}.npz"
        np.savez_compressed(out / mask_path, mask=mask)
        label = dict(
            schema="rua.perception.label.v1",
            target_id=target,
            in_scene=exists,
            visible_pixels=int(mask.sum()),
            visibility="visible" if mask.any() else "unknown" if exists else "absent",
            bbox_xyxy_norm=box,
            anchor_xy_norm=anchor,
            mask=mask_path,
            pixel_sha256=pixel_hash(rgb),
            native_success=bool(env.check_success()),
            temporal_state="unlabelled",
            source="mujoco_geom_instance_mapping",
        )
        if exists and target in env.env.obj_body_id:
            body = env.env.obj_body_id[target]
            label["object_body_position_world_m"] = sim.data.body_xpos[body].tolist()
        write_json(out / annotation_path, label)
        records.append(
            dict(
                schema="rua.perception.sample.v1",
                sample_id=f"{frame}_{target}",
                episode_id=episode,
                split_group=group,
                split=split_for(group),
                input=dict(
                    image=image_path,
                    pixel_sha256=pixel_hash(rgb),
                    width=size,
                    height=size,
                    camera=camera,
                    frame_id=frame_id,
                    simulation_time_s=sim_time_before,
                    captured_at_utc=datetime.now(timezone.utc).isoformat(),
                    target_id=target,
                    query=target.removesuffix("_1").replace("_", " "),
                    depth=f"inputs/{frame}_depth.npz",
                    geometry=f"inputs/{frame}_geometry.json",
                ),
                annotation=annotation_path,
            )
        )
        if box is not None:
            xy = [box[0] * size, box[1] * size, box[2] * size, box[3] * size]
            draw.rectangle(xy, outline="lime", width=2)
            draw.text((xy[0], max(0, xy[1] - 12)), target, fill="lime")
    preview.save(out / f"previews/{frame}.png")
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--tasks", nargs="+", type=int, default=[0])
    parser.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (
        args.size < 2
        or len(set(args.tasks)) != len(args.tasks)
        or len(set(args.seeds)) != len(args.seeds)
    ):
        parser.error("size >= 2 and unique task/seed lists required")
    configure()
    from liberopro.liberopro import benchmark
    from liberopro.liberopro.envs import OffScreenRenderEnv

    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    for name in ("inputs", "labels", "previews"):
        (out / name).mkdir()
    suite = benchmark.get_benchmark(args.suite)()
    rows, episodes = [], []
    started = time.perf_counter()
    result = dict(status="starting", scope="Initial snapshots only; no temporal-state training")
    try:
        for task in args.tasks:
            states = suite.get_task_init_states(task)
            for seed in args.seeds:
                np.random.seed(seed)
                random.seed(seed)
                init = np.asarray(states[seed % len(states)])
                state_hash = hashlib.sha256(init.tobytes()).hexdigest()
                bddl = Path(suite.get_task_bddl_file_path(task))
                bddl_hash = hashlib.sha256(bddl.read_bytes()).hexdigest()
                group = f"{args.suite}/bddl:{bddl_hash}"
                episode = f"{args.suite}_t{task}_s{seed}"
                env = OffScreenRenderEnv(
                    bddl_file_name=suite.get_task_bddl_file_path(task),
                    camera_heights=256,
                    camera_widths=256,
                    camera_depths=True,
                    horizon=55,
                )
                try:
                    env.seed(seed)
                    env.reset()
                    obs = env.set_init_state(init)
                    for _ in range(15):
                        obs, _, _, _ = env.step([0, 0, 0, 0, 0, 0, -1])
                    targets = sorted(env.env.objects_dict)
                    negative = absent_target([*env.env.objects_dict, *env.env.fixtures_dict])
                    if negative is not None:
                        targets.append(negative)
                    for camera in ("agentview", "robot0_eye_in_hand"):
                        rows.extend(
                            capture(env, obs, camera, args.size, out, episode, group, targets)
                        )
                finally:
                    env.close()
                episodes.append(
                    dict(
                        episode_id=episode,
                        suite=args.suite,
                        task=task,
                        seed=seed,
                        init_state_sha256=state_hash,
                        bddl_sha256=bddl_hash,
                        bddl_path=str(bddl),
                        split_group=group,
                        split=split_for(group),
                    )
                )
                write_jsonl(out / "manifest.jsonl", rows)
                write_jsonl(out / "episodes.jsonl", episodes)
                print(json.dumps({"episode": episode, "samples": len(rows)}), flush=True)
        validate_groups(rows)
        result.update(
            status="passed",
            samples=len(rows),
            episodes=len({r["episode_id"] for r in rows}),
            splits=dict(Counter(r["split"] for r in rows)),
            visible_samples=sum(
                json.loads((out / r["annotation"]).read_text())["visible_pixels"] > 0 for r in rows
            ),
            scene_truth_in_policy_inputs=False,
            source_root=str(ROOT),
            total_control_steps_after_reset=0,
            reset_settle_steps_per_episode=15,
            split_unit="BDDL task family, including all seeds/cameras/targets",
            versions={
                package: importlib.metadata.version(package)
                for package in ("mujoco", "robosuite", "numpy")
            },
            collector_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        )
    except Exception as exc:
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        result["wall_s"] = time.perf_counter() - started
        write_json(out / "collection.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
