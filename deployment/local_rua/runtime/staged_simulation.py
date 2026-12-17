import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw
from plan_io import load_plan

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
ROOT = Path(os.environ["RUA_LOCAL_ROOT"])
sys.path.insert(0, str(ROOT / "deployment/hybrid"))

from simulation import LocalSimulation  # noqa: E402
from stage_engine import Check, Stage, run_plan  # noqa: E402


def json_default(value):
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, default=json_default), encoding="utf-8")


class OracleSimulationAdapter:
    def __init__(self, simulation, out, scenario, max_steps, budget_s):
        self.sim, self.out, self.scenario = simulation, out, scenario
        self.max_steps, self.deadline = max_steps, time.perf_counter() + budget_s
        self.events = (out / "events.jsonl").open("w", encoding="utf-8")
        self.actions = (out / "actions.jsonl").open("w", encoding="utf-8")
        self.video = imageio.get_writer(str(out / "episode.mp4"), fps=10, codec="libx264")
        self.label = "initial"
        self.subject = "none"
        self.current_attempt = "normal"
        self.execution_counts, self.recovery_counts = Counter(), Counter()
        self.check_count, self.sequence = 0, 0
        self.miss_injected = False
        self.displacement_injected = False
        self.keyframes = []
        self.initial_positions = {
            name: self.position(name) for name in self.sim.env.env.obj_body_id
        }
        self.physics_s = 0.0
        self.emit({"event": "initial_scene", "positions_m": self.initial_positions})
        self.render(force=True)

    def position(self, name):
        return np.array(self.sim.env.sim.data.body_xpos[self.sim.env.env.obj_body_id[name]])

    def emit(self, row):
        self.sequence += 1
        row = dict(
            row,
            sequence=self.sequence,
            step=self.sim.steps,
            simulation_time_s=float(self.sim.env.sim.data.time),
            wall_monotonic_s=time.perf_counter(),
            evidence_source="simulator_oracle_diagnostic",
        )
        self.events.write(json.dumps(row, default=json_default) + "\n")
        self.events.flush()
        if row["event"] in {
            "stage_started",
            "stage_completed",
            "recovery_started",
            "recovery_finished",
            "plan_blocked",
            "plan_completed",
            "grasp_check",
        }:
            print(json.dumps(row, default=json_default), flush=True)
        if row["event"] in {
            "stage_started",
            "recovery_started",
            "stage_completed",
            "plan_completed",
        }:
            self.label = row["event"] + " " + row.get("stage_id", "")
            self.subject = row.get("subject", self.subject)
            self.render(force=True)

    def render(self, force=False):
        if not force and self.sim.steps % 2:
            return
        obs = self.sim.vla_observation()
        frame = Image.new("RGB", (512, 304), "#16202a")
        frame.paste(Image.fromarray(obs["main_images"]), (0, 48))
        frame.paste(Image.fromarray(obs["wrist_images"]), (256, 48))
        draw = ImageDraw.Draw(frame)
        draw.text((8, 4), f"{self.scenario} | {self.label} | step {self.sim.steps}", fill="white")
        draw.text((8, 24), f"subject: {self.subject} | ORACLE DIAGNOSTIC", fill="#ffd080")
        self.video.append_data(np.asarray(frame))
        if force:
            path = self.out / f"keyframe_{len(self.keyframes):02d}.png"
            frame.save(path)
            self.keyframes.append(path.name)

    def step(self, action):
        if self.sim.steps >= self.max_steps or time.perf_counter() >= self.deadline:
            raise RuntimeError("Execution budget exhausted")
        action = np.asarray(action, dtype=float)
        if action.shape != (7,) or not np.isfinite(action).all():
            raise ValueError("Invalid controller action")
        t = time.perf_counter()
        self.sim.obs, _, _, _ = self.sim.env.step(action)
        self.sim.steps += 1
        self.physics_s += time.perf_counter() - t
        self.actions.write(
            json.dumps(
                {
                    "step": self.sim.steps,
                    "stage": self.label,
                    "subject": self.subject,
                    "attempt": self.current_attempt,
                    "action": action,
                    "simulation_time_s": float(self.sim.env.sim.data.time),
                    "eef_m": self.sim.obs["robot0_eef_pos"],
                    "positions_m": {
                        n: self.position(n) for n in ("alphabet_soup_1", "cream_cheese_1")
                    },
                    "native_success_scorer": bool(self.sim.env.check_success()),
                },
                default=json_default,
            )
            + "\n"
        )
        self.render()

    def wait(self, steps, grip):
        for _ in range(steps):
            self.step([0, 0, 0, 0, 0, 0, grip])

    def move(self, target, grip, label, max_steps=220, clip=0.012, tol=0.004):
        self.label = label
        target = np.asarray(target, dtype=float)
        start = self.sim.steps
        controller = self.sim.controller
        for _ in range(max_steps):
            delta = target - self.sim.obs["robot0_eef_pos"]
            if np.linalg.norm(delta) <= tol:
                break
            world_delta = np.clip(delta, -clip, clip)
            local = (
                controller.origin_ori.T @ world_delta
                if controller.input_ref_frame == "base"
                else world_delta
            )
            scale = (np.array(controller.output_max) - controller.output_min)[:3] / 2
            self.step(np.r_[np.clip(local / scale, -1, 1), [0, 0, 0, grip]])
        distance = float(np.linalg.norm(target - self.sim.obs["robot0_eef_pos"]))
        self.emit(
            {
                "event": "waypoint",
                "label": label,
                "start_step": start,
                "target_m": target,
                "distance_m": distance,
                "reached": distance <= tol,
            }
        )
        if distance > 0.015:
            raise RuntimeError(f"Waypoint {label} unreachable: {distance:.4f}m")

    def place(self, subject, miss=False):
        self.subject = subject
        self.wait(8, -1)
        centre = self.position(subject)
        basket = self.position("basket_1")
        xy = centre[:2] + ([0.09, 0] if miss else np.zeros(2))
        z = centre[2] + (-0.005 if subject == "cream_cheese_1" else 0.01)
        altitude = max(z + 0.28, basket[2] + 0.27)
        current = np.asarray(self.sim.obs["robot0_eef_pos"])
        self.move([*current[:2], altitude], -1, "clear_before_approach")
        self.move([*xy, altitude], -1, "above_target")
        self.move([*xy, z], -1, "descend", clip=0.008)
        self.label = "close_gripper"
        self.wait(15, 1)
        self.move([*xy, z + 0.16], 1, "lift", clip=0.008)
        self.wait(12, 1)
        lift = float(self.position(subject)[2] - centre[2])
        self.emit(
            {
                "event": "grasp_check",
                "subject": subject,
                "lift_m": lift,
                "pass": lift > 0.04,
                "injected_miss": miss,
            }
        )
        if lift <= 0.04:
            self.label = "grasp_failed_release"
            self.wait(10, -1)
            return
        self.move([*xy, altitude], 1, "clear_obstacles")
        offset = [-0.035, 0] if subject == "alphabet_soup_1" else [0.035, 0]
        destination = basket[:2] + offset
        self.move([*destination, altitude], 1, "carry_to_basket")
        self.move([*destination, basket[2] + 0.18], 1, "lower_in_basket", clip=0.006)
        self.label = "release"
        self.wait(35, -1)
        self.move([*destination, altitude], -1, "retreat", clip=0.01)
        self.label = "settle"
        self.wait(20, -1)

    def execute(self, stage):
        self.execution_counts[stage.id] += 1
        self.current_attempt = "normal"
        if (
            self.scenario == "displace_prior"
            and stage.subject == "cream_cheese_1"
            and not self.displacement_injected
        ):
            self.displacement_injected = True
            previous = "alphabet_soup_1"
            self.current_attempt = "fault_injection_velocity_impulse"
            joint = self.sim.env.env.objects_dict[previous].joints[0]
            velocity = np.array([0, -0.8, 3.0, 0, 0, 0])
            before = self.position(previous)
            self.emit(
                {
                    "event": "fault_injection",
                    "type": "velocity_impulse",
                    "subject": previous,
                    "linear_velocity_m_s": velocity[:3],
                    "fault_changes_velocity_only": True,
                    "state_teleport": False,
                }
            )
            self.label = "external_disturbance"
            self.sim.env.sim.data.set_joint_qvel(joint, velocity)
            self.wait(50, -1)
            state = self.check(
                Stage("place_soup", previous, ("in_basket_and_settled",)), "in_basket_and_settled"
            )
            self.emit(
                {
                    "event": "displacement_verified",
                    "subject": previous,
                    "status": state.status,
                    "displacement_m": float(np.linalg.norm(self.position(previous) - before)),
                    "evidence": dict(state.evidence),
                }
            )
            self.current_attempt = "normal"
        miss = (
            self.scenario in {"miss_recover", "miss_stop"}
            and stage.subject == "cream_cheese_1"
            and not self.miss_injected
        )
        if miss:
            self.miss_injected = True
            self.emit(
                {
                    "event": "fault_injection",
                    "type": "grasp_xy_offset",
                    "subject": stage.subject,
                    "offset_m": [0.09, 0],
                    "state_teleport": False,
                }
            )
        self.place(stage.subject, miss=miss)

    def check(self, stage, effect):
        self.check_count += 1
        if effect != "in_basket_and_settled":
            return Check("unknown", {"reason": "unsupported_effect", "source": "oracle"})
        env = self.sim.env.env
        states = env.object_states_dict
        from liberopro.liberopro.envs.predicates.base_predicates import In

        native_in = bool(In()(states[stage.subject], states["basket_1_contain_region"]))
        model = env.objects_dict[stage.subject]
        speed = float(np.linalg.norm(self.sim.env.sim.data.get_body_xvelp(model.root_body)))
        eef_distance = float(
            np.linalg.norm(self.position(stage.subject) - self.sim.obs["robot0_eef_pos"])
        )
        released = float(np.min(np.abs(self.sim.obs["robot0_gripper_qpos"]))) > 0.025
        passed = native_in and speed < 0.03 and eef_distance > 0.09 and released
        evidence = {
            "source": "simulator_oracle_diagnostic",
            "predicate_in": native_in,
            "speed_m_s": speed,
            "eef_distance_m": eef_distance,
            "gripper_open": released,
            "position_m": self.position(stage.subject).tolist(),
            "step": self.sim.steps,
        }
        return Check("pass" if passed else "fail", evidence)

    def recover(self, stage, failures):
        self.recovery_counts[stage.id] += 1
        self.current_attempt = "physical_recovery"
        self.emit(
            {
                "event": "physical_recovery",
                "subject": stage.subject,
                "failed_effects": list(failures),
                "reset_called": False,
                "state_restore_called": False,
            }
        )
        self.place(stage.subject)

    def close(self):
        self.video.close()
        self.events.close()
        self.actions.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--scenario",
        choices=["normal", "miss_recover", "miss_stop", "displace_prior"],
        default="normal",
    )
    parser.add_argument("--suite", default="libero_10")
    parser.add_argument("--task", type=int, default=7)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--plan", type=Path, default=Path(__file__).with_name("two_object_plan.v1.json")
    )
    parser.add_argument("--max-steps", type=int, default=2600)
    parser.add_argument("--max-recoveries", type=int, default=2)
    parser.add_argument("--budget-s", type=float, default=180)
    args = parser.parse_args()
    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    (out / "sources").mkdir()
    source_paths = [
        Path(__file__),
        Path(__file__).with_name("stage_engine.py"),
        Path(__file__).with_name("plan_io.py"),
        ROOT / "deployment/hybrid/simulation.py",
    ]
    for path in source_paths:
        shutil.copyfile(path, out / "sources" / path.name)
    plan, plan_document = load_plan(
        args.plan, {"alphabet_soup_1", "cream_cheese_1"}, {"in_basket_and_settled"}
    )
    shutil.copyfile(args.plan, out / "input_plan.json")
    write_json(
        out / "plan.json",
        {
            "stages": [asdict(s) for s in plan],
            "plan_source": plan_document.get("source", "external_json_source_unspecified"),
            "args": vars(args),
            "truth_for_control": True,
            "truth_for_checks": True,
            "scope": "Oracle adapter validates staged execution and physical recovery only",
        },
    )
    import robosuite.models

    robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
    started = time.perf_counter()
    sim, adapter = None, None
    report = {
        "status": "starting",
        "scenario": args.scenario,
        "truth_for_control": True,
        "truth_for_checks": True,
        "model_requests": 0,
        "online_4b": False,
        "snapshot_restores_during_task": 0,
        "environment_resets_during_task": 0,
        "plan_source": plan_document.get("source", "external_json_source_unspecified"),
        "plan_sha256": hashlib.sha256(args.plan.read_bytes()).hexdigest(),
        "benchmark_claim": False,
    }
    try:
        sim = LocalSimulation(args.suite, args.task, args.seed, args.max_steps, out)
        report["simulation_boot_s"] = time.perf_counter() - started
        adapter = OracleSimulationAdapter(sim, out, args.scenario, args.max_steps, args.budget_s)
        write_json(out / "initial_scene.json", adapter.initial_positions)
        execution_started = time.perf_counter()
        result = run_plan(
            plan,
            adapter.execute,
            adapter.check,
            adapter.recover,
            max_recoveries=0 if args.scenario == "miss_stop" else args.max_recoveries,
            on_event=adapter.emit,
        )
        report["execution_wall_s"] = time.perf_counter() - execution_started
        adapter.render(force=True)
        checks = {stage.id: asdict(adapter.check(stage, stage.effects[0])) for stage in plan}
        report.update(
            status=result.status,
            completed_stages=result.completed,
            blocked_stage=result.blocked_stage,
            reason=result.reason,
            task_language=sim.task_language,
            native_success=bool(sim.env.check_success()),
            final_checks=checks,
            execution_counts=dict(adapter.execution_counts),
            recovery_counts=dict(adapter.recovery_counts),
            check_count=adapter.check_count,
            control_steps=sim.steps,
            simulation_duration_s=sim.steps * 0.05,
            physics_step_wall_s=adapter.physics_s,
            keyframes=adapter.keyframes,
            miss_injected=adapter.miss_injected,
            displacement_injected=adapter.displacement_injected,
        )
        write_json(out / "engine_result.json", asdict(result))
        sheet = Image.new("RGB", (1024, 304 * ((len(adapter.keyframes) + 1) // 2)))
        for i, name in enumerate(adapter.keyframes):
            with Image.open(out / name) as frame:
                sheet.paste(frame, ((i % 2) * 512, (i // 2) * 304))
        sheet.save(out / "overview.png")
    except Exception as exc:
        report.update(status="error", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        if adapter:
            adapter.close()
        if sim:
            sim.env.close()
        report["wall_elapsed_s"] = time.perf_counter() - started
        report["source_sha256"] = {
            p.name: hashlib.sha256((out / "sources" / p.name).read_bytes()).hexdigest()
            for p in source_paths
        }
        write_json(out / "report.json", report)
        print(json.dumps(report, default=json_default), flush=True)


if __name__ == "__main__":
    main()
