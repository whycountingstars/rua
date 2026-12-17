import argparse
import hashlib
import json
import random
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).absolute().parents[1]))
from dataset import pixel_hash, write_json
from local_env import configure


def save_frame(env, obs, camera, size, out, frame, task, class_ids):
    before = float(env.sim.data.time)
    rgb = np.ascontiguousarray(env.sim.render(width=size, height=size, camera_name=camera)[::-1])
    segments = env.sim.render(width=size, height=size, camera_name=camera, segmentation=True)[::-1]
    if float(env.sim.data.time) != before:
        raise RuntimeError("Rendering advanced physics")
    mapping = env.env.model.geom_ids_to_instances
    instance_map = np.zeros((size, size), dtype=np.uint16)
    instances, polygons = [], []
    for target, category in sorted(task["objects"].items()):
        geom_ids = [geom for geom, name in mapping.items() if name == target]
        mask = np.isin(segments[:, :, 1], geom_ids) & (segments[:, :, 0] == 5)
        number = len(instances) + 1
        instance_map[mask] = number
        ys, xs = np.nonzero(mask)
        item = dict(
            target=target,
            category=category,
            class_id=class_ids[category],
            mask_id=number,
            visible_pixels=len(xs),
            bbox_xyxy=None,
            anchor_xy=None,
        )
        if len(xs):
            item["bbox_xyxy"] = [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)]
            distance = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
            y, x = np.unravel_index(distance.argmax(), distance.shape)
            item["anchor_xy"] = [int(x), int(y)]
            contours, _ = cv2.findContours(
                mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            if contours:
                contour = max(contours, key=cv2.contourArea).reshape(-1, 2)
                if len(contour) >= 3:
                    coordinates = (contour.astype(float) / [size, size]).reshape(-1)
                    polygons.append(
                        str(item["class_id"]) + " " + " ".join(f"{v:.6f}" for v in coordinates)
                    )
        instances.append(item)
    split = task["split"]
    image_path = f"images/{split}/{frame}.jpg"
    Image.fromarray(rgb).save(out / image_path, quality=92, subsampling=0)
    decoded = np.asarray(Image.open(out / image_path).convert("RGB"))
    mask_path = f"truth/{frame}.npz"
    np.savez_compressed(out / mask_path, instance_map=instance_map)
    (out / f"labels/{split}/{frame}.txt").write_text("\n".join(polygons) + "\n", encoding="utf-8")
    return dict(
        frame_id=frame,
        image=image_path,
        image_sha256=hashlib.sha256((out / image_path).read_bytes()).hexdigest(),
        pixel_sha256=pixel_hash(decoded),
        source_pixel_sha256=pixel_hash(rgb),
        mask=mask_path,
        camera=camera,
        width=size,
        height=size,
        simulation_time_s=before,
        split=split,
        split_group=task["split_group"],
        suite=task["suite"],
        task=task["task"],
        bddl_sha256=task["bddl_sha256"],
        instances=instances,
        robot_eef_pos=np.asarray(obs["robot0_eef_pos"]).tolist(),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repair-extra-closing-parenthesis", action="store_true")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    configure()
    from liberopro.liberopro import benchmark
    from liberopro.liberopro.envs import OffScreenRenderEnv

    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=True)
    for split in ["train", "validation", "test"]:
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)
    (out / "truth").mkdir(exist_ok=True)
    class_ids = {name: i for i, name in enumerate(plan["classes"])}
    completed = {p.stem for p in (out / "truth").glob("*.json")}
    rows, seen = [], {}
    for path in sorted((out / "truth").glob("*.json")):
        row = json.loads(path.read_text())
        rows.append(row)
        seen[row["source_pixel_sha256"]] = row["split"]
    started = time.perf_counter()
    errors = []
    for task in plan["tasks"]:
        suite = benchmark.get_benchmark(task["suite"])()
        bddl = Path(suite.get_task_bddl_file_path(task["task"]))
        if hashlib.sha256(bddl.read_bytes()).hexdigest() != task["bddl_sha256"]:
            raise ValueError("Actual benchmark task mapping changed")
        if args.repair_extra_closing_parenthesis:
            content = bddl.read_text(encoding="utf-8")
            if content.count("(") - content.count(")") == -1 and content.rstrip().endswith(")"):
                fixed = content.rstrip()[:-1] + "\n"
                balance = 0
                for character in fixed:
                    balance += (character == "(") - (character == ")")
                    if balance < 0:
                        raise ValueError("Malformed BDDL beyond trailing extra parenthesis")
                if balance:
                    raise ValueError("Unbalanced repaired BDDL")
                repair_dir = out / "bddl_repairs" / task["suite"]
                repair_dir.mkdir(parents=True, exist_ok=True)
                repaired = repair_dir / bddl.name
                repaired.write_text(fixed, encoding="utf-8")
                write_json(
                    repaired.with_suffix(".json"),
                    dict(
                        original_path=str(bddl),
                        original_sha256=task["bddl_sha256"],
                        repaired_sha256=hashlib.sha256(repaired.read_bytes()).hexdigest(),
                        change="Remove one unmatched final closing parenthesis only",
                        original_source_modified=False,
                    ),
                )
                bddl = repaired
        for seed in plan["seeds"]:
            prefix = f"{task['suite']}_t{task['task']}_s{seed}"
            if all(
                f"{prefix}_v{v}_{camera}" in completed
                for v in range(4)
                for camera in ["agentview", "robot0_eye_in_hand"]
            ):
                continue
            env = None
            try:
                random.seed(seed)
                np.random.seed(seed)
                env = OffScreenRenderEnv(
                    bddl_file_name=str(bddl),
                    camera_heights=128,
                    camera_widths=128,
                    camera_depths=False,
                    horizon=180,
                    ignore_done=True,
                )
                env.seed(seed)
                obs = env.reset()
                states = suite.get_task_init_states(task["task"])
                if len(states):
                    obs = env.set_init_state(np.asarray(states[seed % len(states)]))
                    init_mode = "official_init_state"
                else:
                    init_mode = "seeded_reset_official_init_file_empty"
                for _ in range(15):
                    obs, _, _, _ = env.step([0, 0, 0, 0, 0, 0, -1])
                poses = [(0, 0, 0), (0, 0, 0.08), (-0.08, 0.04, 0), (0.16, -0.08, 0)]
                for view, delta in enumerate(poses):
                    if view:
                        for _ in range(18):
                            action = [float(v / 18 / 0.05) for v in delta] + [0, 0, 0, -1]
                            obs, _, _, _ = env.step(action)
                    for camera in ["agentview", "robot0_eye_in_hand"]:
                        frame = f"{prefix}_v{view}_{camera}"
                        if frame in completed:
                            continue
                        row = save_frame(
                            env, obs, camera, plan["size"], out, frame, task, class_ids
                        )
                        row["init_mode"] = init_mode
                        row["loaded_bddl_sha256"] = hashlib.sha256(bddl.read_bytes()).hexdigest()
                        old = seen.setdefault(row["source_pixel_sha256"], row["split"])
                        if old != row["split"]:
                            raise ValueError(
                                "Identical source RGB across splits; collection must be repaired"
                            )
                        write_json(out / "truth" / f"{frame}.json", row)
                        completed.add(frame)
                        rows.append(row)
                print(
                    json.dumps(
                        dict(
                            episode=prefix,
                            frames=len(rows),
                            elapsed_s=round(time.perf_counter() - started, 1),
                        )
                    ),
                    flush=True,
                )
            except Exception as exc:
                errors.append(
                    dict(
                        episode=prefix,
                        error=f"{type(exc).__name__}: {exc}",
                        traceback=traceback.format_exc(),
                    )
                )
                write_json(out / "errors.json", errors)
                print(json.dumps(errors[-1]), flush=True)
            finally:
                if env is not None:
                    env.close()
    rows.sort(key=lambda r: r["frame_id"])
    (out / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    dataset = dict(
        path=out.as_posix(),
        train="images/train",
        val="images/validation",
        test="images/test",
        names=plan["classes"],
    )
    import yaml

    (out / "dataset.yaml").write_text(yaml.safe_dump(dataset), encoding="utf-8")
    report = dict(
        status="complete" if not errors else "partial",
        frames=len(rows),
        errors=errors,
        splits=dict(Counter(r["split"] for r in rows)),
        plan_sha256=hashlib.sha256(args.plan.read_bytes()).hexdigest(),
        wall_s=time.perf_counter() - started,
        real_robot=False,
        model_calls=0,
    )
    write_json(out / "collection.json", report)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
