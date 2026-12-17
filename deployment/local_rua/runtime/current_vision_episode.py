import argparse
import base64
import hashlib
import io
import json
import os
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
ROOT = Path(os.environ["RUA_LOCAL_ROOT"])
sys.path.insert(0, str(ROOT / "deployment"))
from local_env import configure  # noqa: E402

configure()
import imageio.v2 as imageio  # noqa: E402
import numpy as np  # noqa: E402
from online_pipeline import OnlineEpisode, save  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from planner_client import PlannerClient  # noqa: E402
from simulation import LocalSimulation  # noqa: E402
from visual_acceptance import world_point  # noqa: E402


def select_target(prediction, noun, minimum=0.35):
    phrase = noun.lower().replace("_", " ")
    category = next(
        (
            v
            for k, v in [
                ("bottle", "bottle"),
                ("mug", "mug"),
                ("cup", "mug"),
                ("laptop", "laptop_computer"),
            ]
            if k in phrase
        ),
        None,
    )
    if category is None:
        return None, "unsupported_category"
    if re.search(r"\b(white|yellow|red|green|blue|left|right|front|back)\b", phrase):
        return None, "appearance_or_instance_qualifier_not_certified"
    candidates = [
        p for p in prediction["parents"] if p["category"] == category and p["confidence"] >= minimum
    ]
    if len(candidates) != 1:
        return None, "missing_or_ambiguous_instance"
    chosen = candidates[0]
    box = chosen["bbox_xyxy"]
    parts = [
        p
        for p in prediction["parts"]
        if p["category"].split(":")[0] == category
        and np.allclose(p["parent_bbox_xyxy"], box, rtol=0, atol=0.01)
    ]
    point = (
        max(parts, key=lambda p: p["confidence"])["point_xy"]
        if parts
        else [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
    )
    return dict(
        **chosen,
        anchor_xy=point,
        anchor_source="predicted_part" if parts else "predicted_object_box_center",
    ), "experimental_uncalibrated"


class VisionBridge:
    def __init__(self, out, ledger, endpoint):
        self.out, self.ledger, self.endpoint = out, ledger, endpoint
        self.out.mkdir(parents=True, exist_ok=True)
        self.index = 0

    def observe(self, sim):
        captured = sim.capture()
        name = f"frame_{self.index:04d}"
        self.index += 1
        started = time.monotonic()
        buffer = io.BytesIO()
        Image.fromarray(captured["rgb"]).save(buffer, format="PNG")
        request = urllib.request.Request(
            self.endpoint,
            json.dumps({"png": base64.b64encode(buffer.getvalue()).decode()}).encode(),
            headers={"Content-Type": "application/json"},
        )
        status = "failed"
        prediction = None
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                prediction = json.loads(response.read())
            if prediction["pixel_sha256"] != hashlib.sha256(captured["rgb"].tobytes()).hexdigest():
                raise ValueError("Vision response frame mismatch")
            status = "ok"
        finally:
            ended = time.monotonic()
            self.ledger.record_call(
                "vision",
                request_id=name,
                model="YOLO11m-960-FP16+clean256-point-refiner",
                submitted_s=started,
                finished_s=ended,
                blocking_intervals_s=[(started, ended)],
                status=status,
                usage_applicable=False,
                server_inference_s=prediction.get("model_pipeline_s") if prediction else None,
            )
        prediction.update(
            frame_id=sim.steps,
            observation_id=name,
            captured_s=captured["captured_s"],
            client_s=ended - started,
        )
        (self.out / f"{name}.png").write_bytes(buffer.getvalue())
        np.savez_compressed(
            self.out / f"{name}_rgbd.npz",
            depth=captured["depth"],
            intrinsic=captured["intrinsic"],
            cam2world=captured["cam2world"],
        )
        preview = Image.fromarray(captured["rgb"])
        draw = ImageDraw.Draw(preview)
        for parent in prediction["parents"]:
            box = parent["bbox_xyxy"]
            draw.rectangle(box, outline="#00ee99", width=2)
            draw.text(
                (box[0], max(0, box[1] - 12)),
                f"{parent['category']} {parent['confidence']:.2f}",
                fill="#00ee99",
            )
        for part in prediction["parts"]:
            x, y = part["point_xy"]
            draw.ellipse([x - 4, y - 4, x + 4, y + 4], fill="#ff5577")
        preview.save(self.out / f"{name}_overlay.png")
        with (self.out / "observations.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(prediction) + "\n")
        return captured, prediction

    def verify(self, sim, row):
        _, prediction = self.observe(sim)
        return {
            "status": "unknown",
            "reason": "object_or_part_presence_does_not_certify_goal_relation",
            "acceptance_goal": row["acceptance_goal"],
            "observation": prediction["observation_id"],
            "parent_count": len(prediction["parents"]),
            "part_count": len(prediction["parts"]),
        }


class CurrentEpisode(OnlineEpisode):
    def approach(self, row):
        if not self.args.approach:
            return
        for _ in range(10):
            if not self.available() or self.sim.success:
                break
            captured, prediction = self.vision.observe(self.sim)
            chosen, reason = select_target(prediction, row["subject"])
            if chosen is None:
                self.emit("handoff_vla", reason=reason)
                return
            point = world_point(captured, chosen["anchor_xy"])
            if point is None or not np.isfinite(point).all():
                self.emit("handoff_vla", reason="invalid_depth")
                return
            eef = captured["eef_world_m"]
            if np.linalg.norm(eef[:2] - point[:2]) < 0.035 and eef[2] - point[2] < 0.15:
                self.emit("handoff_vla", reason="visible_pregrasp_region")
                return
            waypoint = point + [0, 0, 0.18]
            self.emit(
                "experimental_visual_approach",
                world_point=point.tolist(),
                waypoint=waypoint.tolist(),
                source=chosen,
                calibrated=False,
            )
            started = time.monotonic()
            self.sim.approach(waypoint, steps=8)
            self.operation_s += time.monotonic() - started
            self.frame()

    def run(self):
        try:
            np.random.seed(self.args.seed)
            random.seed(self.args.seed)
            import robosuite.models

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
                perception_policy="experimental_approach"
                if self.args.approach
                else ("observation_only" if self.args.mode == "observe" else "stage_checks_only"),
                reliability_gate_passed=False,
                semantic_4b_used=False,
                checkpoint_detector_sha256="d5ffc1a674953a08e11a8d21e022781b1b23a19b730afc309290bd9fb5305b95",
                checkpoint_head_sha256="f31bd2b62987e26d2d5d9002e888da15d7ed56114020ce1c52f1cd5bb81b8e8b",
            )
            if self.args.mode == "probe":
                self.vision = VisionBridge(
                    self.out / "current_vision", self.ledger, self.args.vision_endpoint
                )
                self.vision.observe(self.sim)
                self.report.update(status="perception_probe_only", pipeline_completed=False)
                return self.report
            from rpent.robots.components.pi05_vla_client import Pi05VLAClient
            from rpent.utils.rpc import make_rpc_client

            self.rpc = make_rpc_client(self.args.vla_endpoint, enable_sessions=False)
            self.rpc.call("healthz", timeout_s=10)
            self.vla = Pi05VLAClient(self.rpc, embodiment="libero")
            self.planner = PlannerClient(self.out / "planner", self.ledger, max_calls=5)
            self.vision = (
                VisionBridge(self.out / "current_vision", self.ledger, self.args.vision_endpoint)
                if self.args.mode != "vla_only"
                else None
            )
            self.verifier = self.vision
            self.video = imageio.get_writer(str(self.out / "episode.mp4"), fps=10, codec="libx264")
            self.frame()
            self.emit("episode_started", task=self.sim.task_language)
            if self.args.mode == "staged":
                status = self.staged()
            else:
                if self.vision:
                    self.vision.observe(self.sim)
                while self.available() and not self.sim.success:
                    self.chunks(self.sim.task_language, self.args.check_every)
                    if self.vision:
                        self.vision.observe(self.sim)
                status = "execution_finished"
            self.report.update(status=status, pipeline_completed=status == "plan_finished")
        except Exception as exc:
            import traceback

            (self.out / "error_traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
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
    parser.add_argument("--mode", choices=["staged", "observe", "vla_only", "probe"], required=True)
    parser.add_argument("--suite", default="libero_goal")
    parser.add_argument("--task", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--max-steps", type=int, default=500)
    parser.add_argument("--budget-s", type=float, default=420)
    parser.add_argument("--check-every", type=int, default=100)
    parser.add_argument("--stage-rounds", type=int, default=4)
    parser.add_argument("--vla-endpoint", default="http://127.0.0.1:18927")
    parser.add_argument("--vision-endpoint", default="http://127.0.0.1:18771")
    parser.add_argument("--approach", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.absolute()
    args.out.mkdir(parents=True, exist_ok=False)
    source = args.out / "source"
    source.mkdir()
    for path in [
        Path(__file__),
        Path(__file__).with_name("current_vision_service.py"),
        Path(__file__).with_name("online_pipeline.py"),
        ROOT / "deployment/hybrid/simulation.py",
        ROOT / "deployment/training/part_point_refiner.py",
    ]:
        (source / path.name).write_bytes(path.read_bytes())
    save(
        args.out / "config.json",
        {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
    )
    CurrentEpisode(args).run()


if __name__ == "__main__":
    main()
