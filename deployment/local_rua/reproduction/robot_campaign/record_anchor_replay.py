import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--episode-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--apparatus", type=Path, required=True)
    parser.add_argument("--bridge", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.bridge.resolve()))
    from anchor_rebinding_apparatus import translate

    apparatus = json.loads(args.apparatus.read_bytes())
    work = args.work_root.resolve()
    source = work / "campaign/evidence" / args.episode_id
    row = json.loads((source / "episode.json").read_bytes())
    calls = [json.loads(line) for line in (source / "calls.jsonl").read_text().splitlines()]
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(work / "runtime"))
    import cv2
    import envadapter as env
    import observe
    from api import API
    from common import limits_of, monitor_of

    campaign = json.loads((work / "campaign/campaign.json").read_bytes())
    task = env.setup(work / "campaign", row["task"], row["seed"])
    layout = json.loads((work / "campaign/splits" / (str(row["seed"]) + ".json")).read_bytes())
    if not env.layouts_match(env.layout(task), layout["layout"]):
        raise ValueError("replay_initial_layout_mismatch")
    monitor = env.attach_monitor(task, limits_of(campaign), monitor_of(campaign))
    rgb, _, _ = observe.capture(task)
    width, height = rgb.shape[1], rgb.shape[0]
    writer = cv2.VideoWriter(
        str(args.out / "replay.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (width, height)
    )
    if not writer.isOpened():
        raise RuntimeError("replay_video_writer_failed")
    frames, checks = [], []
    intervened = False

    def capture():
        rgb, _, _ = observe.capture(task)
        writer.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        frames.append(
            dict(step=monitor.steps, rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest())
        )
        return rgb

    start_rgb = capture()
    cv2.imwrite(str(args.out / "initial.png"), cv2.cvtColor(start_rgb, cv2.COLOR_RGB2BGR))
    original_step = monitor.step
    interval = max(1, round(0.1 / monitor.dt))

    def recording_step():
        original_step()
        if monitor.steps % interval == 0:
            capture()

    monitor.step = recording_step
    api = API(task, args.out, limits_of(campaign), None, {})
    for item in calls:
        method, values = item["method"], item["args"]
        if method == "observe":
            actual = item["result"]
            capture()
        elif method == "move_pose":
            actual = api.move_pose(values["arm"], values["pose"])
        elif method == "gripper":
            actual = api.gripper(values["arm"], values["value"])
        elif method == "wait":
            actual = api.wait(values["seconds"])
        else:
            raise ValueError("unsupported_recorded_primitive:" + method)
        checks.append(
            dict(
                index=item["i"],
                method=method,
                result_match=actual == item["result"],
                step_match=monitor.steps == item["sim_steps"],
                steps=monitor.steps,
                expected_steps=item["sim_steps"],
            )
        )
        if not intervened:
            if method != "observe" or monitor.steps != apparatus["steps_before"]:
                raise ValueError("anchor_replay_intervention_trigger_mismatch")
            translate(task, apparatus["commanded_y"], args.out)
            intervened = True
            capture()
        image = capture()
        cv2.imwrite(
            str(args.out / f"primitive_{item['i']:02d}.png"),
            cv2.cvtColor(image, cv2.COLOR_RGB2BGR),
        )
    env.settle(task, row["settle_seconds"])
    success = bool(task.check_success())
    final = capture()
    cv2.imwrite(str(args.out / "final.png"), cv2.cvtColor(final, cv2.COLOR_RGB2BGR))
    writer.release()
    task.close_env()
    report = dict(
        episode_id=args.episode_id,
        source_episode=row,
        gpu_uuid=os.environ.get("CUDA_VISIBLE_DEVICES"),
        replay_only=True,
        artificial_intervention_replayed_after_first_recorded_observation=intervened,
        source_apparatus_sha256=hashlib.sha256(args.apparatus.read_bytes()).hexdigest(),
        outcome_not_used_as_new_policy_score=True,
        policy_episode=False,
        recorded_observations_reused_without_new_perception=True,
        initial_layout_match=True,
        official_success=success,
        original_success=row["official_success"],
        success_match=success == row["official_success"],
        primitive_checks=checks,
        all_steps_match=all(c["step_match"] for c in checks),
        all_results_match=all(c["result_match"] for c in checks),
        frames=frames,
        video_fps=10,
        capture_affects_wall_time=True,
        wall_time_comparison_allowed=False,
    )
    (args.out / "replay.json").write_text(json.dumps(report, indent=2))
    print(
        json.dumps(
            {key: value for key, value in report.items() if key not in {"frames", "source_episode"}}
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
