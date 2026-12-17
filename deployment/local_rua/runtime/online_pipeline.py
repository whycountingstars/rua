import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
ROOT = Path(os.environ["RUA_LOCAL_ROOT"])
sys.path.insert(0, str(ROOT / "deployment/hybrid"))
sys.path.insert(0, str(ROOT / "deployment/local_rua/evaluation"))

from model_wait_ledger import ModelWaitLedger  # noqa: E402
from planner_client import PLAN_PROMPT, PlannerClient, validate_plan  # noqa: E402
from simulation import LocalSimulation  # noqa: E402
from visual_acceptance import LearnedVision  # noqa: E402
from visual_goal_verifier import VisualGoalVerifier  # noqa: E402


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


class OnlineEpisode:
    def __init__(self, args):
        self.args, self.out = args, args.out
        self.sim, self.rpc, self.video = None, None, None
        self.operation_s = 0.0
        self.vla_calls = self.sequence = 0
        self.start = time.monotonic()
        self.deadline = self.start + args.budget_s
        self.ledger = ModelWaitLedger(self.out / "model_wait.jsonl", episode_id=self.out.name)
        self.events = (self.out / "events.jsonl").open("w", encoding="utf-8")
        self.completed = []
        self.report = {
            "status": "starting",
            "environment_success": False,
            "mode": args.mode,
            "suite": args.suite,
            "task": args.task,
            "seed": args.seed,
            "truth_for_control": False,
            "native_success_terminal_supervisor": True,
            "policy_receives_native_success": False,
            "baseline_identity": "matched_ablation_not_native_RPent",
        }

    def emit(self, event, **fields):
        row = dict(
            event=event,
            step=self.sim.steps if self.sim else 0,
            monotonic_s=time.monotonic(),
            **fields,
        )
        self.events.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.events.flush()
        print(json.dumps(row, ensure_ascii=True), flush=True)

    def available(self):
        return self.sim.steps < self.args.max_steps and time.monotonic() < self.deadline

    def frame(self):
        obs = self.sim.vla_observation()
        frame = Image.new("RGB", (512, 288), "#16202a")
        frame.paste(Image.fromarray(obs["main_images"]), (0, 32))
        frame.paste(Image.fromarray(obs["wrist_images"]), (256, 32))
        ImageDraw.Draw(frame).text(
            (8, 8), f"{self.args.mode} | step {self.sim.steps}", fill="white"
        )
        self.video.append_data(np.asarray(frame))

    def step(self, action, owner):
        started = time.monotonic()
        self.sim.step(action, owner)
        self.operation_s += time.monotonic() - started
        if self.sim.steps % 5 == 0:
            self.frame()

    def chunks(self, instruction, steps):
        beginning = self.sim.steps
        while self.available() and not self.sim.success and self.sim.steps - beginning < steps:
            obs = self.sim.vla_observation()
            obs["task_descriptions"] = instruction
            self.vla_calls += 1
            request_id = f"vla_{self.vla_calls:04d}"
            started = time.monotonic()
            status = "failed"
            try:
                actions = np.asarray(self.vla.predict(obs, options={"mode": "eval"}))
                if actions.ndim != 2 or actions.shape[1] != 7 or not np.isfinite(actions).all():
                    raise ValueError("Invalid VLA action chunk")
                status = "ok"
            finally:
                ended = time.monotonic()
                self.ledger.record_call(
                    "vla",
                    request_id=request_id,
                    model="Pi05-LIBERO-130",
                    submitted_s=started,
                    finished_s=ended,
                    blocking_intervals_s=[(started, ended)],
                    status=status,
                    usage_applicable=False,
                )
            executed = 0
            for action in actions:
                if not self.available() or self.sim.success or self.sim.steps - beginning >= steps:
                    break
                self.step(action, "vla")
                executed += 1
            self.emit(
                "vla_chunk",
                request_id=request_id,
                rpc_s=ended - started,
                instruction=instruction,
                executed=executed,
                discarded=len(actions) - executed,
            )

    def verify(self, row):
        if not self.available():
            return {"status": "unknown", "evidence": "episode_budget_exhausted"}
        result = self.verifier.verify(self.sim, row)
        status = result.get("status") if isinstance(result, dict) else None
        if status not in {"pass", "fail", "unknown"}:
            status = "unknown"
        result = {**result, "status": status}
        self.emit("stage_verified", stage_id=row["id"], finding=result)
        return result

    def approach(self, row):
        if row["skill"] != "pick_place" or not self.vision:
            return
        for _ in range(10):
            if not self.available() or self.sim.success:
                break
            capture, prediction = self.vision.observe(self.sim)
            location = self.vision.locate(capture, prediction, row["subject"])
            if location is None:
                self.emit("handoff_vla", reason="target_missing_or_ambiguous")
                return
            point = np.asarray(location["point_world_m"])
            eef = capture["eef_world_m"]
            if np.linalg.norm(eef[:2] - point[:2]) < 0.035 and eef[2] - point[2] < 0.15:
                self.emit("handoff_vla", reason="visible_pregrasp_region")
                return
            waypoint = point + [0, 0, 0.18]
            started = time.monotonic()
            self.sim.approach(waypoint, steps=8)
            self.operation_s += time.monotonic() - started
            self.frame()

    def staged(self):
        plan = self.planner.ask(PLAN_PROMPT, self.sim.task_language, max_tokens=700)
        rows = validate_plan(plan)
        save(self.out / "plan.json", plan)
        for row in rows:
            if not self.available() or self.sim.success:
                break
            self.emit("stage_started", stage=row)
            self.approach(row)
            instruction = self.skill_instruction(row)
            accepted = False
            for attempt in range(self.args.stage_rounds):
                self.chunks(instruction, self.args.check_every)
                finding = self.verify(row)
                if finding["status"] == "pass":
                    accepted = True
                    break
                if not self.available() or self.sim.success:
                    break
                self.emit(
                    "stage_continues",
                    stage_id=row["id"],
                    attempt=attempt + 1,
                    reason=finding["status"],
                )
            if not accepted:
                self.emit("stage_unresolved", stage_id=row["id"])
                return "stage_unresolved"
            self.completed.append(row)
            for prior in self.completed[:-1]:
                finding = self.verify(prior)
                if finding["status"] == "fail" and self.available():
                    self.emit("local_recovery", stage_id=prior["id"])
                    self.chunks(self.skill_instruction(prior), self.args.check_every)
                    finding = self.verify(prior)
                if finding["status"] != "pass":
                    return "persistent_effect_unresolved"
        return "plan_finished"

    @staticmethod
    def skill_instruction(row):
        if row.get("instruction"):
            return row["instruction"]
        if row["skill"] == "pick_place":
            return f"put the {row['subject']} in the {row['destination']}"
        return f"{row['skill'].replace('_', ' ')} the {row['subject']}"

    def reactive(self):
        while self.available() and not self.sim.success:
            obs = self.sim.vla_observation()
            response = self.planner.ask(
                "Choose the next single-subject action using both current views. "
                'Return JSON {"instruction":"brief action", "done":false}. Set done true only if '
                "all requested relations are visibly satisfied. Do not invent coordinates.",
                self.sim.task_language,
                [obs["main_images"], obs["wrist_images"]],
                max_tokens=150,
            )
            self.emit("reactive_decision", response=response)
            if response.get("done") is True:
                return "agent_declared_complete"
            instruction = response.get("instruction")
            if not isinstance(instruction, str) or not instruction.strip():
                raise ValueError("Empty reactive instruction")
            self.chunks(instruction, self.args.check_every)
        return "execution_finished"

    def run(self):
        try:
            import robosuite.models

            if os.name == "nt":
                robosuite.models.assets_root = str(
                    ROOT / ".venv/Lib/site-packages/robosuite/models/assets"
                )
            self.sim = LocalSimulation(
                self.args.suite, self.args.task, self.args.seed, self.args.max_steps, self.out
            )
            self.report.update(
                task_language=self.sim.task_language,
                initial_pixel_sha256=self.sim.initial_digest,
                initial_state_sha256=hashlib.sha256(
                    self.sim.env.sim.get_state().flatten().tobytes()
                ).hexdigest(),
            )
            from rpent.robots.components.pi05_vla_client import Pi05VLAClient
            from rpent.utils.rpc import make_rpc_client

            self.rpc = make_rpc_client(self.args.vla_endpoint, enable_sessions=False)
            self.rpc.call("healthz", timeout_s=10)
            self.vla = Pi05VLAClient(self.rpc, embodiment="libero")
            self.planner = PlannerClient(
                self.out / "planner", self.ledger, max_calls=self.args.max_planner_calls
            )
            self.verifier = (
                VisualGoalVerifier(self.out / "visual_goal", self.ledger)
                if self.args.mode == "staged"
                else None
            )
            if self.args.verifier_endpoint:
                raise ValueError(
                    "Stage acceptance uses a local vision detector; remote verifiers are disabled"
                )
            self.vision = (
                LearnedVision(
                    self.out / "detections",
                    self.ledger,
                    locator=self.verifier.detector if self.verifier else None,
                )
                if self.args.approach
                else None
            )
            self.video = imageio.get_writer(str(self.out / "episode.mp4"), fps=10, codec="libx264")
            self.frame()
            self.emit("episode_started", task=self.sim.task_language)
            if self.args.mode == "staged":
                status = self.staged()
            elif self.args.mode == "reactive":
                status = self.reactive()
            else:
                self.chunks(self.sim.task_language, self.args.max_steps)
                status = "execution_finished"
            self.report["status"] = status
            self.report["pipeline_completed"] = status == "plan_finished"
        except Exception as exc:
            self.report.update(status="error", error=f"{type(exc).__name__}: {exc}")
            self.emit("episode_error", error=self.report["error"])
        finally:
            if self.sim:
                self.report.update(
                    environment_success=bool(self.sim.env.check_success()),
                    ever_native_success=bool(self.sim.success),
                    steps=self.sim.steps,
                )
                self.sim.close()
            if self.video:
                self.video.close()
            self.report.update(
                operation_s=self.operation_s,
                episode_s=time.monotonic() - self.start,
                vla_calls=self.vla_calls,
                completed_stages=[r["id"] for r in self.completed],
                accounting=self.ledger.summary(),
            )
            save(self.out / "result.json", self.report)
            self.emit("episode_finished", result=self.report)
            self.events.close()
        return self.report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["staged", "reactive", "vla_only"], required=True)
    parser.add_argument("--suite", default="libero_10")
    parser.add_argument("--task", type=int, default=7)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--max-steps", type=int, default=1000)
    parser.add_argument("--budget-s", type=float, default=600)
    parser.add_argument("--check-every", type=int, default=100)
    parser.add_argument("--stage-rounds", type=int, default=5)
    parser.add_argument("--max-planner-calls", type=int, default=40)
    parser.add_argument("--vla-endpoint", default="http://127.0.0.1:18927")
    parser.add_argument("--verifier-endpoint")
    parser.add_argument("--approach", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.absolute()
    args.out.mkdir(parents=True, exist_ok=False)
    source = args.out / "source"
    source.mkdir()
    for path in [
        *Path(__file__).parent.glob("*.py"),
        ROOT / "deployment/local_rua/evaluation/model_wait_ledger.py",
    ]:
        (source / path.name).write_bytes(path.read_bytes())
    save(
        args.out / "config.json",
        {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
    )
    OnlineEpisode(args).run()


if __name__ == "__main__":
    main()
