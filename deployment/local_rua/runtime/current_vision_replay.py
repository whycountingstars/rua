import argparse
import hashlib
import json
import random
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from current_vision_episode import ROOT, LocalSimulation
from PIL import Image, ImageDraw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--episode", type=Path, required=True)
    args = parser.parse_args()
    episode = args.episode.absolute()
    result = json.loads((episode / "result.json").read_bytes())
    config = json.loads((episode / "config.json").read_bytes())
    actions = [json.loads(line) for line in (episode / "actions.jsonl").read_bytes().splitlines()]
    out = episode / "replay"
    out.mkdir(exist_ok=False)
    random.seed(config["seed"])
    np.random.seed(config["seed"])
    import robosuite.models

    robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
    sim = LocalSimulation(config["suite"], config["task"], config["seed"], config["max_steps"], out)
    initial = hashlib.sha256(sim.env.sim.get_state().flatten().tobytes()).hexdigest()
    report = {
        "action_replay_only": True,
        "fresh_policy_episode": False,
        "initial_state_matches": initial == result["initial_state_sha256"],
        "initial_pixels_match": sim.initial_digest == result["initial_pixel_sha256"],
        "max_eef_error_m": 0.0,
        "native_success_mismatches": 0,
        "steps": 0,
        "fps": 20,
        "start_end_hold_s": 1,
        "model_wait_in_video": False,
    }
    goals = sim.env.env.parsed_problem["goal_state"]
    goal_history = []
    report["goal_predicates_evaluation_only"] = goals
    report["goal_first_true_step"] = [None] * len(goals)

    def frame():
        obs = sim.vla_observation()
        image = Image.new("RGB", (512, 288), "#16202a")
        image.paste(Image.fromarray(obs["main_images"]), (0, 32))
        image.paste(Image.fromarray(obs["wrist_images"]), (256, 32))
        ImageDraw.Draw(image).text((8, 8), f"Recorded actions | step {sim.steps}", fill="white")
        return np.asarray(image)

    try:
        with imageio.get_writer(str(out / "episode_20fps.mp4"), fps=20, codec="libx264") as video:
            image = frame()
            for _ in range(20):
                video.append_data(image)
            for row in actions:
                sim.step(row["action"], row["owner"])
                error = float(np.linalg.norm(sim.obs["robot0_eef_pos"] - row["eef_world_m"]))
                report["max_eef_error_m"] = max(report["max_eef_error_m"], error)
                report["native_success_mismatches"] += sim.success != row["native_success"]
                report["steps"] += 1
                values = [bool(sim.env.env._eval_predicate(goal)) for goal in goals]
                goal_history.append({"step": sim.steps, "goals": values, "evaluation_only": True})
                for index, value in enumerate(values):
                    if value and report["goal_first_true_step"][index] is None:
                        report["goal_first_true_step"][index] = sim.steps
                video.append_data(frame())
            image = frame()
            for _ in range(20):
                video.append_data(image)
        report["final_native_success"] = sim.success
        report["final_goal_values"] = goal_history[-1]["goals"] if goal_history else []
        report["verified"] = all(
            [
                report["initial_state_matches"],
                report["initial_pixels_match"],
                report["max_eef_error_m"] < 1e-6,
                report["native_success_mismatches"] == 0,
                sim.success == result["ever_native_success"],
                sim.steps == len(actions),
            ]
        )
    finally:
        sim.close()
        (out / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (out / "partial_goals.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in goal_history), encoding="utf-8"
        )
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
