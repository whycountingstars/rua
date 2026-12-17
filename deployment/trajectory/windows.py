import argparse
import base64
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import (  # noqa: E402
    load_dataset,
    pixel_hash,
    read_jsonl,
    validate_groups,
    write_json,
    write_jsonl,
)

STATES = (
    "supported",
    "settling",
    "contact_candidate",
    "held",
    "released_or_dropped",
    "airborne",
    "settled",
    "unknown",
)
PROMPT = (
    "Observe the target across the ordered camera frames and measured robot states. "
    "Return only JSON with target_id, state and events. "
    "state must be supported|settling|contact_candidate|held|"
    "released_or_dropped|airborne|settled|unknown. "
    "events is a list from lifted|lost_grasp|settled, "
    "restricted to visible changes within this window. "
    "A closed gripper or commanded movement does not prove the target is held. "
    "If evidence is insufficient or the target is not observable, use unknown and empty events. "
    "Do not infer native task completion, contact forces, object world coordinates, or intention."
)


def build_user_content(window, *, embed_images=False):
    data = window["input"]
    content = [dict(type="text", text=PROMPT + " Target: " + data["target_id"] + ".")]
    for frame in data["frames"]:
        path = Path(frame["image"]).resolve()
        if path.parent.name != "inputs":
            raise ValueError("Window image must be an original inputs/ RGB file")
        with Image.open(path) as image:
            rgb = np.asarray(image.convert("RGB"))
        if pixel_hash(rgb) != frame["pixel_sha256"]:
            raise ValueError("Window image digest mismatch")
        content.append(
            dict(
                type="text",
                text=json.dumps(
                    dict(
                        camera=frame["camera"],
                        time_from_window_start_s=frame["relative_time_s"],
                    ),
                    separators=(",", ":"),
                ),
            )
        )
        if embed_images:
            content.append(
                dict(
                    type="image_url",
                    image_url=dict(
                        url="data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
                    ),
                )
            )
        else:
            content.append(dict(type="image", image=str(path)))
    allowed = (
        "time_from_window_start_s",
        "eef_position_world_m",
        "eef_quaternion_xyzw",
        "gripper_qpos",
        "preceding_action",
    )
    observed = [{key: row[key] for key in allowed} for row in data["robot_states"]]
    content.append(dict(type="text", text="Measured robot states: " + json.dumps(observed)))
    return content


def build_windows(root, history_frames=3):
    _, samples = load_dataset(root / "manifest.jsonl")
    audit = json.loads((root / "audit.json").read_text())
    if (
        audit["input_truth_digest"]
        != hashlib.sha256((root / "truth.jsonl").read_bytes()).hexdigest()
    ):
        raise ValueError("Source audit no longer matches truth stream")
    if audit["missing_event_images"]:
        raise ValueError("Event image coverage incomplete; recollect before building windows")
    truth = {r["control_step"]: r for r in read_jsonl(root / "truth.jsonl")}
    robot = {r["control_step"]: r for r in read_jsonl(root / "robot_stream.jsonl")}
    frames = defaultdict(list)
    for sample in samples:
        frames[sample["input"]["frame_id"]].append(sample)
    stride = json.loads((root / "config.json").read_text())["stride"]
    steps = sorted(step for step in frames if step % stride == 0)
    visibility = {
        step: any(
            json.loads((root / s["annotation"]).read_text())["visible_pixels"] >= 20 for s in values
        )
        for step, values in frames.items()
    }
    windows = []
    for index in range(history_frames - 1, len(steps)):
        context = steps[index - history_frames + 1 : index + 1]
        end = steps[index]
        latest = frames[end][0]
        start_time = truth[context[0]]["simulation_time_s"]
        end_time = truth[end]["simulation_time_s"]
        images, observed, visible_pixels = [], [], []
        for step in context:
            if len({s["input"]["camera"] for s in frames[step]}) != 2:
                raise ValueError("Expected two independent cameras at each captured step")
            for sample in sorted(frames[step], key=lambda s: s["input"]["camera"]):
                data = sample["input"]
                label = json.loads((root / sample["annotation"]).read_text())
                images.append(
                    dict(
                        image=str((root / data["image"]).absolute()),
                        pixel_sha256=data["pixel_sha256"],
                        camera=data["camera"],
                        control_step=step,
                        relative_time_s=data["simulation_time_s"] - start_time,
                    )
                )
                if step == end:
                    visible_pixels.append(label["visible_pixels"])
            row = {
                key: robot[step][key]
                for key in (
                    "eef_position_world_m",
                    "eef_quaternion_xyzw",
                    "gripper_qpos",
                    "preceding_action",
                )
            }
            row["time_from_window_start_s"] = robot[step]["simulation_time_s"] - start_time
            observed.append(row)
        visible = max(visible_pixels) >= 20
        answer = dict(
            target_id=latest["input"]["target_id"],
            state=truth[end]["temporal"]["state"] if visible else "unknown",
            events=[],
        )
        if visible:
            answer["events"] = sorted(
                {
                    event
                    for row in truth.values()
                    if start_time < row["simulation_time_s"] <= end_time
                    and any(visibility[s] for s in context if s < row["control_step"])
                    and any(visibility[s] for s in context if s >= row["control_step"])
                    for event in row["temporal"]["events"]
                }
            )
        windows.append(
            dict(
                schema="rua.temporal.window.v1",
                sample_id=latest["episode_id"] + f"_window_{end:06d}",
                episode_id=latest["episode_id"],
                split_group=latest["split_group"],
                split=latest["split"],
                input=dict(
                    target_id=latest["input"]["target_id"],
                    frames=images,
                    robot_states=observed,
                    end_control_step=end,
                    pixel_sha256=images[-1]["pixel_sha256"],
                ),
                label=dict(
                    answer=answer,
                    observable_in_latest_pair=visible,
                    latest_visible_pixels=visible_pixels,
                    source_truth_state=truth[end]["temporal"]["state"],
                    quality="causal_simulator_heuristic_requires_review",
                    native_success=truth[end]["native_success"],
                    label_time_s=end_time,
                ),
                source_run=str(root.absolute()),
            )
        )
    return windows


def export_bundle(sources, out, history_frames=3):
    if history_frames < 2:
        raise ValueError("Temporal windows require at least two capture timestamps")
    windows = []
    source_samples = []
    for root in sources:
        _, samples = load_dataset(root / "manifest.jsonl")
        source_samples.extend(samples)
        windows.extend(build_windows(root, history_frames))
    validate_groups(source_samples)
    seen = set()
    for window in windows:
        if window["sample_id"] in seen:
            raise ValueError("Duplicate window ID; choose a single version of each episode")
        seen.add(window["sample_id"])
    out.mkdir(parents=True, exist_ok=False)
    (out / "labels").mkdir()
    manifest, sft = [], defaultdict(list)
    for window in windows:
        label = window.pop("label")
        label_path = f"labels/{window['sample_id']}.json"
        write_json(out / label_path, label)
        window["annotation"] = label_path
        manifest.append(window)
        answer = label["answer"]
        sft[window["split"]].append(
            dict(
                schema="rua.temporal.sft.v1",
                sample_id=window["sample_id"],
                split_group=window["split_group"],
                split=window["split"],
                messages=[
                    dict(role="user", content=build_user_content(window)),
                    dict(
                        role="assistant",
                        content=[dict(type="text", text=json.dumps(answer, separators=(",", ":")))],
                    ),
                ],
                supervision_quality=label["quality"],
            )
        )
    write_jsonl(out / "manifest.jsonl", manifest)
    for split, records in sft.items():
        write_jsonl(out / f"{split}.jsonl", records)
    states = {
        split: dict(
            Counter(
                json.loads(row["messages"][1]["content"][0]["text"])["state"] for row in records
            )
        )
        for split, records in sft.items()
    }
    result = dict(
        status="passed",
        source_runs=[str(p.absolute()) for p in sources],
        sources=len(sources),
        windows=len(windows),
        history_capture_times=history_frames,
        images_per_window=history_frames * 2,
        model_input_sampling="uniform_control_step_grid; diagnostic event frames excluded",
        splits={s: len(v) for s, v in sft.items()},
        states_by_split=states,
        missing_splits=sorted({"train", "validation", "test"} - set(sft)),
        training_started=False,
        training_ready=False,
        limitations=[
            "small number of scripted trajectories, heuristic truth labels require review",
            "low-friction slip is a deliberate physics perturbation, not benchmark performance",
            "no task-completion targets; dataset has no positive native task success",
            "image paths reference source runs; copy/rewrite before remote training",
            "request construction excludes label, action stage, contacts and object pose",
            "simulated sampling frequency is not measured model inference FPS",
        ],
    )
    write_json(out / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--history-frames", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(export_bundle(args.runs, args.out, args.history_frames), indent=2))


if __name__ == "__main__":
    main()
