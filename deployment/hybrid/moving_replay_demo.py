import argparse
import json
import os
import shutil
import time
from pathlib import Path

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw
from snapshot_replay_probe import (
    ROOT,
    LocalSimulation,
    capture,
    compare,
    digest,
    file_sha256,
    json_value,
    restore_checkpoint_candidate,
    snapshot_components,
    state_diff,
)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, default=json_value), encoding="utf-8")


def observe(sim):
    row = capture(sim)
    row["ctrl"] = np.asarray(sim.env.sim.data.ctrl).copy()
    row["depth"] = {key: digest(value) for key, value in sim.obs.items() if key.endswith("_depth")}
    row["scorer_native_success"] = bool(sim.env.check_success())
    row["scorer_object_pos"] = np.asarray(
        sim.env.sim.data.body_xpos[sim.env.env.obj_body_id["alphabet_soup_1"]]
    ).copy()
    return row


def annotated(row, title):
    frame = Image.new("RGB", (512, 288), "#16202a")
    frame.paste(Image.fromarray(row["main_image"]), (0, 32))
    frame.paste(Image.fromarray(row["wrist_image"]), (256, 32))
    ImageDraw.Draw(frame).text(
        (8, 8),
        f"{title} | step {row['local_steps']} | success {row['scorer_native_success']}",
        fill="white",
    )
    return frame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkpoint-step", type=int, default=204)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument(
        "--actions",
        type=Path,
        default=ROOT / "runs/A_trajectory_20261203_success01/robot_stream.jsonl",
    )
    args = parser.parse_args()
    actions = [
        row["preceding_action"]
        for line in args.actions.read_text(encoding="utf-8").splitlines()
        if (row := json.loads(line))["preceding_action"] is not None
    ]
    if not 0 < args.checkpoint_step < len(actions) or args.repeats < 1:
        parser.error("Require an interior checkpoint and at least one repeat")
    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    for source in (
        Path(__file__),
        Path(__file__).with_name("snapshot_replay_probe.py"),
        Path(__file__).with_name("simulation.py"),
    ):
        shutil.copyfile(source, out / source.name)
    write_json(out / "actions.json", actions)
    write_json(
        out / "config.json",
        {
            "suite": "libero_object_swap",
            "task": 0,
            "seed": 0,
            "checkpoint_step": args.checkpoint_step,
            "repeats": args.repeats,
            "historical_action_source": str(args.actions),
            "action_source_sha256": file_sha256(args.actions),
            "scope": "Recorded truth-guided action playback; no online model or policy evaluation",
            "state_tolerance": 1e-10,
            "rgb_requirement": "exact SHA",
            "depth_requirement": "exact SHA",
        },
    )
    import robosuite.models

    robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
    started = time.monotonic()
    sim = None
    report = {"status": "running", "model_requests": 0, "benchmark_claim": False}
    try:
        sim = LocalSimulation("libero_object_swap", 0, 0, 1200, out)
        initial = observe(sim)
        reference = []
        video_frames = []
        timing = {"physics_step_s": 0.0, "capture_and_scorer_s": 0.0, "restore_s": 0.0}

        def step(action, phase):
            t = time.monotonic()
            sim.obs, _, _, _ = sim.env.step(np.asarray(action))
            sim.steps += 1
            timing["physics_step_s"] += time.monotonic() - t
            t = time.monotonic()
            row = observe(sim)
            timing["capture_and_scorer_s"] += time.monotonic() - t
            log.write(
                json.dumps(
                    {
                        "phase": phase,
                        "step": sim.steps,
                        "action": action,
                        "eef_m": row["eef"],
                        "scorer_object_pos_m": row["scorer_object_pos"],
                        "scorer_native_success": row["scorer_native_success"],
                        "main_sha256": row["main_sha256"],
                        "wrist_sha256": row["wrist_sha256"],
                        "depth_sha256": row["depth"],
                        "ctrl": row["ctrl"],
                    },
                    default=json_value,
                )
                + "\n"
            )
            return row

        with (out / "telemetry.jsonl").open("w", encoding="utf-8") as log:
            with imageio.get_writer(str(out / "baseline.mp4"), fps=10, codec="libx264") as writer:
                for index, action in enumerate(actions, 1):
                    row = step(action, "baseline")
                    reference.append(row)
                    if index % 2 == 0:
                        frame = annotated(row, "Recorded grasp / carry / place")
                        writer.append_data(np.asarray(frame))
                        if index % 4 == 0:
                            video_frames.append(frame)
                    if index == args.checkpoint_step:
                        checkpoint = row
                        arrays = snapshot_components(sim, "checkpoint")
                        np.savez_compressed(
                            out / "checkpoint.npz", flat=row["mujoco_state"], **arrays
                        )
                        annotated(row, "Saved checkpoint: object lifted").save(
                            out / "checkpoint.png"
                        )
                    if index % 100 == 0:
                        print(json.dumps({"phase": "baseline", "step": index}), flush=True)
            suffix = reference[args.checkpoint_step :]
            repeats = []
            for repeat in range(args.repeats):
                before = observe(sim)
                for _ in range(16):
                    disturbed = step([0.6, -0.5, 0.4, 0, 0, 0, -1], f"disturb_{repeat}")
                annotated(disturbed, "Different actions before restore").save(
                    out / f"disturbed_{repeat}.png"
                )
                t = time.monotonic()
                restore_checkpoint_candidate(
                    sim, checkpoint["mujoco_state"], arrays, "checkpoint", checkpoint, True
                )
                restore_s = time.monotonic() - t
                timing["restore_s"] += restore_s
                boundary = observe(sim)
                rows = []
                comparison_frames = []
                with imageio.get_writer(
                    str(out / f"replay_{repeat}.mp4"), fps=10, codec="libx264"
                ) as writer:
                    for index, action in enumerate(actions[args.checkpoint_step :]):
                        row = step(action, f"replay_{repeat}")
                        rows.append(row)
                        if index % 2 == 0:
                            left = annotated(suffix[index], "Original continuation")
                            right = annotated(row, f"Restored continuation {repeat + 1}")
                            frame = Image.new("RGB", (1024, 288))
                            frame.paste(left, (0, 0))
                            frame.paste(right, (512, 0))
                            writer.append_data(np.asarray(frame))
                            if repeat == 0 and index % 4 == 0:
                                comparison_frames.append(frame)
                differences = compare(suffix, rows)
                for entry, a, b in zip(differences, suffix, rows, strict=True):
                    entry["ctrl_max_abs_diff"] = float(np.max(np.abs(a["ctrl"] - b["ctrl"])))
                    entry["depth_sha_matches"] = a["depth"] == b["depth"]
                    entry["native_success_matches"] = (
                        a["scorer_native_success"] == b["scorer_native_success"]
                    )
                write_json(out / f"replay_{repeat}_differences.json", differences)
                matched = sum(
                    d["mujoco_state_max_abs_diff"] <= 1e-10
                    and d["ctrl_max_abs_diff"] <= 1e-10
                    and d["main_image_sha_matches"]
                    and d["wrist_image_sha_matches"]
                    and d["depth_sha_matches"]
                    and d["observable_state_matches"]
                    and d["native_success_matches"]
                    and d["action_step_matches"]
                    and d["env_timestep_matches"]
                    and d["env_cur_time_abs_diff"] <= 1e-10
                    for d in differences
                )
                item = {
                    "repeat": repeat,
                    "steps": len(rows),
                    "matching_steps": matched,
                    "restore_s": restore_s,
                    "boundary": state_diff(checkpoint, boundary),
                    "disturbance_eef_displacement_m": float(
                        np.linalg.norm(disturbed["eef"] - before["eef"])
                    ),
                    "max_state_abs_diff": max(d["mujoco_state_max_abs_diff"] for d in differences),
                    "max_ctrl_abs_diff": max(d["ctrl_max_abs_diff"] for d in differences),
                    "main_exact_frames": sum(d["main_image_sha_matches"] for d in differences),
                    "wrist_exact_frames": sum(d["wrist_image_sha_matches"] for d in differences),
                    "depth_exact_frames": sum(d["depth_sha_matches"] for d in differences),
                    "final_native_success": rows[-1]["scorer_native_success"],
                }
                repeats.append(item)
                if comparison_frames:
                    comparison_frames[0].save(
                        out / "comparison.gif",
                        save_all=True,
                        append_images=comparison_frames[1:],
                        duration=200,
                        loop=0,
                    )
                print(json.dumps({"phase": "replay_done", **item}), flush=True)
            video_frames[0].save(
                out / "baseline.gif",
                save_all=True,
                append_images=video_frames[1:],
                duration=200,
                loop=0,
            )
            sheet = Image.new("RGB", (1024, 864))
            for cell, index in enumerate((0, 100, 203, 355, 488, len(reference) - 1)):
                sheet.paste(
                    annotated(reference[index], "Actual simulation"),
                    ((cell % 2) * 512, (cell // 2) * 288),
                )
            sheet.save(out / "overview.png")
            historical = [
                json.loads(line) for line in args.actions.read_text(encoding="utf-8").splitlines()
            ]
            historical_eef = np.asarray([r["eef_position_world_m"] for r in historical[1:]])
            report.update(
                status="completed",
                suite="libero_object_swap",
                task=0,
                seed=0,
                task_language=sim.task_language,
                action_steps=len(actions),
                simulated_duration_s=len(actions) * 0.05,
                nonzero_translation_actions=sum(np.any(np.asarray(a[:3]) != 0) for a in actions),
                eef_path_length_m=float(
                    sum(
                        np.linalg.norm(b["eef"] - a["eef"])
                        for a, b in zip([initial] + reference[:-1], reference, strict=True)
                    )
                ),
                object_max_lift_m=float(
                    max(r["scorer_object_pos"][2] for r in reference)
                    - initial["scorer_object_pos"][2]
                ),
                baseline_final_native_success=reference[-1]["scorer_native_success"],
                baseline_first_native_success_step=next(
                    (r["local_steps"] for r in reference if r["scorer_native_success"]), None
                ),
                historical_eef_max_abs_diff_m=float(
                    np.max(np.abs(np.asarray([r["eef"] for r in reference]) - historical_eef))
                ),
                checkpoint_step=args.checkpoint_step,
                replay_results=repeats,
                timing=timing,
                full_project_gate0_pass=False,
                limitations=[
                    "One task and seed, recorded truth-guided actions, no online model.",
                    "Repeated restores share one checkpoint; not independent samples.",
                    "No cloud token or model latency comparison.",
                    "Only captured state fields and these action sequences are checked.",
                ],
            )
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        if sim is not None:
            sim.env.close()
        report["wall_elapsed_s"] = time.monotonic() - started
        report["source_sha256"] = {
            name: file_sha256(out / name)
            for name in ("moving_replay_demo.py", "snapshot_replay_probe.py", "simulation.py")
        }
        write_json(out / "report.json", report)
        print(json.dumps(report, default=json_value), flush=True)


if __name__ == "__main__":
    main()
