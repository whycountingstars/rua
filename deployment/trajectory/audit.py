import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from labels_v2 import labeller_for
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import load_dataset, pixel_hash, read_jsonl, write_json  # noqa: E402


def audit(root):
    _, manifest = load_dataset(root / "manifest.jsonl")
    truth = read_jsonl(root / "truth.jsonl")
    robot = read_jsonl(root / "robot_stream.jsonl")
    if len(truth) != len(robot) or not truth:
        raise ValueError("Incomplete truth/robot streams")
    schema = truth[0]["temporal"]["schema"].rsplit(".", 1)[-1]
    labeller = labeller_for(schema, truth[0]["temporal"]["thresholds"])
    by_step = {}
    for i, (row, observed) in enumerate(zip(truth, robot, strict=True)):
        if row["control_step"] != i or observed["control_step"] != i:
            raise ValueError("Control stream has gaps or duplicate steps")
        if row["simulation_time_s"] != observed["simulation_time_s"]:
            raise ValueError("Robot and truth clocks differ")
        if i and abs(row["simulation_time_s"] - truth[i - 1]["simulation_time_s"] - 0.05) > 1e-6:
            raise ValueError("Unexpected control timestep")
        if labeller.update(row) != row["temporal"]:
            raise ValueError("Stored temporal labels differ from causal replay")
        forbidden = {
            "contacts",
            "object_position_world_m",
            "object_quaternion_wxyz",
            "relative_to_eef_m",
            "temporal",
            "native_success",
            "collection_stage",
        }
        if forbidden & set(observed):
            raise ValueError("Privileged state leaked into robot inputs")
        by_step[i] = row
    image_count, event_frames, event_steps = set(), set(), set()
    for sample in manifest:
        data = sample["input"]
        step = data["frame_id"]
        if step not in by_step or data["simulation_time_s"] != by_step[step]["simulation_time_s"]:
            raise ValueError("Image/robot/truth frame mismatch")
        if sample["episode_id"] != by_step[step]["episode_id"]:
            raise ValueError("Image belongs to a different episode")
        image_path = root / data["image"]
        with Image.open(image_path) as image:
            rgb = np.asarray(image.convert("RGB"))
        label = json.loads((root / sample["annotation"]).read_text())
        if (
            pixel_hash(rgb) != label["pixel_sha256"]
            or label["pixel_sha256"] != data["pixel_sha256"]
        ):
            raise ValueError("Pixel digest mismatch")
        mask = np.load(root / label["mask"], allow_pickle=False)["mask"]
        if mask.shape != rgb.shape[:2] or int(mask.sum()) != label["visible_pixels"]:
            raise ValueError("Mask/RGB geometry mismatch")
        if label["temporal"] != by_step[step]["temporal"]:
            raise ValueError("Frame temporal label mismatch")
        image_count.add(data["image"])
        if label["temporal"]["events"]:
            event_frames.add(step)
    for row in truth:
        if row["temporal"]["events"]:
            event_steps.add(row["control_step"])
    critical = [r for r in truth if r["temporal"]["events"]]
    result = dict(
        status="passed",
        episode_id=truth[0]["episode_id"],
        records=len(truth),
        manifest_samples=len(manifest),
        images=len(image_count),
        causal_replay_matches=True,
        annotation_version=schema,
        robot_inputs_exclude_privileged_fields=True,
        states=dict(Counter(r["temporal"]["state"] for r in truth)),
        event_count=dict(Counter(e for r in truth for e in r["temporal"]["events"])),
        event_control_steps=sorted(event_steps),
        event_steps_with_images=sorted(event_frames),
        missing_event_images=sorted(event_steps - event_frames),
        max_height_above_initial_m=max(r["object_position_world_m"][2] for r in truth)
        - truth[0]["object_position_world_m"][2],
        held_without_dual_contact=sum(
            r["temporal"]["state"] == "held"
            and not (r["left_finger_contact"] and r["right_finger_contact"])
            for r in truth
        ),
        held_with_support=sum(
            r["temporal"]["state"] == "held" and r["support_contact"] for r in truth
        ),
        native_success_any=any(r["native_success"] for r in truth),
        events=[
            dict(
                control_step=r["control_step"],
                simulation_time_s=r["simulation_time_s"],
                events=r["temporal"]["events"],
                stage=r["collection_stage"],
                action_gripper=robot[r["control_step"]]["preceding_action"][-1],
            )
            for r in critical
        ],
        input_truth_digest=hashlib.sha256((root / "truth.jsonl").read_bytes()).hexdigest(),
        annotation_quality="simulator_heuristic_automatically_checked_not_human_certified",
        training_ready=False,
    )
    draw_montage(root, manifest, truth)
    return result


def draw_montage(root, manifest, truth):
    selected = [truth[0]["control_step"], truth[-1]["control_step"]]
    selected += [r["control_step"] for r in truth if r["temporal"]["events"]]
    selected += [r["control_step"] for r in truth if r["collection_stage"] == "hold_attempt"][:1]
    frames = {s["input"]["frame_id"]: s for s in manifest if s["input"]["camera"] == "agentview"}
    closest = sorted({min(frames, key=lambda frame: abs(frame - step)) for step in selected})
    montage = Image.new("RGB", (320 * len(closest), 360), "white")
    draw = ImageDraw.Draw(montage)
    for i, step in enumerate(closest):
        with Image.open(root / frames[step]["input"]["image"]) as image:
            montage.paste(image.convert("RGB").resize((320, 320)), (i * 320, 0))
        row = truth[step]
        text = f"step {step}: {row['temporal']['state']}\n" + ",".join(row["temporal"]["events"])
        draw.text((i * 320 + 4, 324), text, fill="black")
    montage.save(root / "audit_montage.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    if (args.run / "audit.json").exists():
        parser.error("Audit output already exists")
    result = audit(args.run)
    write_json(args.run / "audit.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
