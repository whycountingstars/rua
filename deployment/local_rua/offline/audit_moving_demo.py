import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / "runs/A_moving_sim_20261208_v1"
OUT = ROOT / "runs/B_local_rua_audit_20261208/moving_demo_review.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    report = read_json(RUN / "report.json")
    config = read_json(RUN / "config.json")
    actions = read_json(RUN / "actions.json")
    historical_path = Path(config["historical_action_source"])
    historical = [
        json.loads(line) for line in historical_path.read_text(encoding="utf-8").splitlines()
    ]
    historical_actions = [
        row["preceding_action"] for row in historical if row["preceding_action"] is not None
    ]
    assert actions == historical_actions
    assert sha(historical_path) == config["action_source_sha256"]
    source_matches = {
        name: sha(RUN / name) == value for name, value in report["source_sha256"].items()
    }
    assert all(source_matches.values())
    rows = [json.loads(line) for line in (RUN / "telemetry.jsonl").read_text().splitlines()]
    baseline = [row for row in rows if row["phase"] == "baseline"]
    checkpoint = config["checkpoint_step"]
    suffix = baseline[checkpoint:]
    assert len(baseline) == len(actions) == report["action_steps"]
    assert [row["action"] for row in baseline] == actions
    nonzero = sum(any(value != 0 for value in action[:3]) for action in actions)
    assert nonzero == report["nonzero_translation_actions"]
    first_success = next(row["step"] for row in baseline if row["scorer_native_success"])
    assert first_success == report["baseline_first_native_success_step"]
    repeats = []
    for item in report["replay_results"]:
        repeat = item["repeat"]
        replay = [row for row in rows if row["phase"] == f"replay_{repeat}"]
        disturbed = [row for row in rows if row["phase"] == f"disturb_{repeat}"]
        diffs = read_json(RUN / f"replay_{repeat}_differences.json")
        assert len(replay) == len(suffix) == len(diffs) == item["steps"]
        assert len(disturbed) == 16
        checks = {
            field: all(
                left[field] == right[field] for left, right in zip(suffix, replay, strict=True)
            )
            for field in (
                "step",
                "action",
                "eef_m",
                "scorer_object_pos_m",
                "scorer_native_success",
                "main_sha256",
                "wrist_sha256",
                "depth_sha256",
                "ctrl",
            )
        }
        assert all(checks.values())
        assert all(
            row[key]
            for row in diffs
            for key in (
                "action_step_matches",
                "env_timestep_matches",
                "main_image_sha_matches",
                "wrist_image_sha_matches",
                "observable_state_matches",
                "depth_sha_matches",
                "native_success_matches",
            )
        )
        max_diffs = {
            key: max(row[key] for row in diffs)
            for key in (
                "mujoco_state_max_abs_diff",
                "mujoco_time_abs_diff",
                "env_cur_time_abs_diff",
                "eef_max_abs_diff",
                "gripper_max_abs_diff",
                "ctrl_max_abs_diff",
                "main_image_mean_abs_diff",
                "wrist_image_mean_abs_diff",
            )
        }
        assert all(value == 0 for value in max_diffs.values())
        displacement = float(
            np.linalg.norm(np.array(disturbed[-1]["eef_m"]) - baseline[-1]["eef_m"])
        )
        assert abs(displacement - item["disturbance_eef_displacement_m"]) < 1e-12
        repeats.append(
            {
                "repeat": repeat,
                "steps": len(replay),
                "telemetry_exact_fields": checks,
                "reported_difference_maxima": max_diffs,
                "disturbance_eef_displacement_m": displacement,
            }
        )
    images = {}
    for name in (
        "overview.png",
        "checkpoint.png",
        "disturbed_0.png",
        "baseline.gif",
        "comparison.gif",
    ):
        with Image.open(RUN / name) as img:
            frames = getattr(img, "n_frames", 1)
            img.seek(frames - 1)
            img.load()
            images[name] = {"size": list(img.size), "frames": frames}
    review = {
        "status": "existing_artifacts_crosschecked_no_simulator_run",
        "source_run": str(RUN.relative_to(ROOT)),
        "report_sha256": sha(RUN / "report.json"),
        "action_source_sha256_matches": True,
        "source_archive_sha256_matches": source_matches,
        "baseline_steps": len(baseline),
        "nonzero_translation_actions": nonzero,
        "first_native_success_step": first_success,
        "telemetry_rows": len(rows),
        "repeats": repeats,
        "decoded_images": images,
        "full_project_gate0_pass": report["full_project_gate0_pass"],
        "limitations": [
            "Recorded truth-guided actions; not an autonomous model or policy result.",
            "One task, one seed, one checkpoint, three same-instance repeats.",
            (
                "Replay raw MuJoCo arrays are not persisted; state maxima are checked from "
                "recorded differences."
            ),
            (
                "Telemetry permits an independent exact check of actions, ctrl, EEF, RGB/depth "
                "digests and scorer outputs."
            ),
            "Depth equality is verified by recorded digest, not reconstructed image bytes.",
            "A zero measured restore duration is limited by the host clock resolution.",
        ],
    }
    OUT.write_text(json.dumps(review, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(OUT), "replay_steps": [r["steps"] for r in repeats]}))


if __name__ == "__main__":
    main()
