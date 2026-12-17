import argparse
import json
import time
from pathlib import Path

import numpy as np
from current_vision_episode import CurrentEpisode, save, world_point


class SeededVLA:
    def __init__(self, client):
        self.client, self.calls = client, 0

    def predict(self, obs, options=None):
        seed = 26120900 + self.calls
        self.calls += 1
        return self.client.predict(obs, options={**(options or {}), "noise_seed": seed})


class TaskFitEpisode(CurrentEpisode):
    def staged(self):
        self.vla = SeededVLA(self.vla)
        self.report.update(
            experiment_route=self.args.route,
            mode="single_skill_ablation",
            not_a_stage_pipeline_test=True,
            noise_seed_rule="26120900 + zero_based_model_request_index",
            target_identity_rule="exactly_one_predicted_mug_above_0.35; color_not_certified",
            fine_grasp_claim=False,
        )
        if self.args.route != "direct":
            self.preapproach()
        while self.available() and not self.sim.success:
            self.chunks(self.sim.task_language, 100)
        return "execution_finished"

    def preapproach(self):
        for iteration in range(8):
            if not self.available() or self.sim.success:
                break
            captured, prediction = self.vision.observe(self.sim)
            found = [
                p
                for p in prediction["parents"]
                if p["category"] == "mug" and p["confidence"] >= 0.35
            ]
            if len(found) != 1:
                self.emit("handoff_vla", reason="missing_or_ambiguous_mug", iteration=iteration)
                return
            chosen = found[0]
            box = chosen["bbox_xyxy"]
            center = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
            parts = [
                p
                for p in prediction["parts"]
                if p["category"] == "mug:handle"
                and np.allclose(p["parent_bbox_xyxy"], box, rtol=0, atol=0.01)
            ]
            if self.args.route == "part" and not parts:
                self.emit("handoff_vla", reason="part_unavailable", iteration=iteration)
                return
            xy = (
                max(parts, key=lambda p: p["confidence"])["point_xy"]
                if self.args.route == "part"
                else center
            )
            point = world_point(captured, xy)
            if point is None or not np.isfinite(point).all():
                self.emit("handoff_vla", reason="invalid_depth", iteration=iteration)
                return
            waypoint = point + [0, 0, 0.18]
            eef = captured["eef_world_m"]
            if np.linalg.norm(eef[:2] - point[:2]) < 0.025 and abs(eef[2] - waypoint[2]) < 0.035:
                self.emit("handoff_vla", reason="reached_predicted_pregrasp", iteration=iteration)
                return
            self.emit(
                "visual_approach",
                route=self.args.route,
                iteration=iteration,
                source=chosen,
                anchor_xy=xy,
                point_world_m=point.tolist(),
                waypoint=waypoint.tolist(),
                part_confidence=max(p["confidence"] for p in parts) if parts else None,
                calibrated=False,
            )
            started = time.monotonic()
            result = self.sim.approach(waypoint, steps=8)
            self.operation_s += time.monotonic() - started
            self.frame()
            self.emit("visual_approach_executed", **result)
        self.emit("handoff_vla", reason="preapproach_iteration_budget")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--route", choices=["direct", "center", "part"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.mode = "staged"
    args.suite = "libero_90"
    args.task = 76
    args.seed = 0
    args.max_steps = 300
    args.budget_s = 300
    args.check_every = 100
    args.stage_rounds = 3
    args.approach = args.route != "direct"
    args.vla_endpoint = "http://127.0.0.1:18976"
    args.vision_endpoint = "http://127.0.0.1:18772"
    args.out = args.out.absolute()
    args.out.mkdir(parents=True, exist_ok=False)
    source = args.out / "source"
    source.mkdir()
    for path in [
        Path(__file__),
        Path(__file__).with_name("current_vision_episode.py"),
        Path(__file__).with_name("online_pipeline.py"),
    ]:
        (source / path.name).write_bytes(path.read_bytes())
    save(
        args.out / "config.json",
        {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
    )
    report = TaskFitEpisode(args).run()
    print(
        json.dumps(
            {
                k: report.get(k)
                for k in [
                    "status",
                    "environment_success",
                    "steps",
                    "experiment_route",
                    "operation_s",
                    "episode_s",
                ]
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
