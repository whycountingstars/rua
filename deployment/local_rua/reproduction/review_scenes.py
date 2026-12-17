import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/local_rua/offline"))
from visual_acceptance_binding import load_frame  # noqa: E402


def read(path):
    return json.loads(path.read_text("utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    data = args.data
    plan = read(data / "plan.json")
    reports = []
    montage = Image.new("RGB", (4 * 256, len(plan["cases"]) * 285), "#142030")
    draw = ImageDraw.Draw(montage)
    for row_index, case in enumerate(plan["cases"]):
        stem = f"{case['suite']}_t{case['task']}"
        base = data / stem
        result = read(base / "result.json") if (base / "result.json").exists() else {}
        truth = {}
        frames = []
        for column, frame in enumerate(result.get("frames", [])):
            folder = base / frame["directory"]
            original = read(folder / "input.json")
            assert sha(folder / "input.json") == frame["input_manifest_sha256"]
            adapted = {
                **{k: v for k, v in original.items() if k not in {"rgb", "rgb_sha256"}},
                "image": original["rgb"],
                "image_sha256": original["rgb_sha256"],
                "binding_schema": "rua.visual.bound_frame.v1",
                "binding_provenance": "new_capture_before_any_model_prediction",
            }
            rgb, _ = load_frame(
                folder,
                adapted,
                expected_sample_id=original["sample_id"],
                expected_step=0,
                expected_camera="agentview",
            )
            save(folder / "bound_input.json", adapted)
            truth[frame["directory"]] = read(folder / "evaluation_only/truth.json")
            assert truth[frame["directory"]]["rendering_did_not_advance_time"]
            frames.append(frame)
            montage.paste(Image.fromarray(rgb).resize((256, 256)), (column * 256, row_index * 285))
            draw.text(
                (column * 256 + 5, row_index * 285 + 259),
                f"{stem} | {frame['directory']}",
                fill="white",
            )
        regular = [f for f in frames if not f["repeat"]]
        pairs = []
        for a, b in itertools.combinations(regular, 2):
            ta, tb = truth[a["directory"]], truth[b["directory"]]
            distances = {
                name: float(
                    np.linalg.norm(
                        np.asarray(pose["position_m"]) - tb["object_poses"][name]["position_m"]
                    )
                )
                for name, pose in ta["object_poses"].items()
            }
            pairs.append(
                dict(
                    indices=[a["initial_index"], b["initial_index"]],
                    max_object_translation_m=max(distances.values(), default=0),
                    object_translations_m=distances,
                    distinct_at_frozen_translation_threshold=any(
                        v >= plan["pairwise_threshold_m"] for v in distances.values()
                    ),
                    pixels_equal=a["pixel_sha256"] == b["pixel_sha256"],
                )
            )
        repeat = next((f for f in frames if f["repeat"]), None)
        first = next((f for f in regular if f["initial_index"] == 0), None)
        repeat_pixels = (
            repeat is not None
            and first is not None
            and (first["pixel_sha256"] == repeat["pixel_sha256"])
        )
        repeat_state = (
            repeat is not None
            and first is not None
            and np.array_equal(
                np.load(base / first["directory"] / "evaluation_only/settled_state.npy"),
                np.load(base / repeat["directory"] / "evaluation_only/settled_state.npy"),
            )
        )
        reports.append(
            dict(
                **case,
                status=result.get("status", "missing_result"),
                valid_frames=len(frames),
                regular_initial_indices=[f["initial_index"] for f in regular],
                missing_initial_indices=[
                    i for i in [0, 1, 2] if i >= result.get("available_initial_states", 0)
                ],
                failures=result.get("failures", []),
                repeat_pixels_equal=repeat_pixels,
                repeat_flat_state_equal=bool(repeat_state),
                all_pairwise_translations_distinct=len(pairs) == 3
                and all(p["distinct_at_frozen_translation_threshold"] for p in pairs),
                pairs=pairs,
                initially_native_success=[
                    truth[f["directory"]]["settled_native_success"] for f in regular
                ],
                settled_goal_values=[truth[f["directory"]]["settled_goal_values"] for f in regular],
            )
        )
    montage.save(data / "overview.jpg", quality=93)
    summary = dict(
        tasks=len(reports),
        valid_frames=sum(r["valid_frames"] for r in reports),
        tasks_with_three_pairwise_translated_initial_layouts=sum(
            r["all_pairwise_translations_distinct"] for r in reports
        ),
        tasks_with_exact_repeat_pixels=sum(r["repeat_pixels_equal"] for r in reports),
        tasks_with_exact_repeat_flat_state=sum(r["repeat_flat_state_equal"] for r in reports),
        initial_native_success_count=sum(sum(r["initially_native_success"]) for r in reports),
        input_source_files_unchanged=read(data / "run_receipt.json")["source_files_unchanged"],
        fresh_policy_episodes=0,
        scope="scene_feasibility_and_translation_diversity_not_independent_task_test_or_policy_success",
        limitations=[
            "three_indices_are_development_layouts_not_a_new_task_holdout",
            "root_body_translation_does_not_certify_joint_or_support_diversity",
            "raw_geom_segmentation_has_no_frozen_geom_to_instance_map_for_scoring",
            "no_full_visual_identity_relation_release_backend_or_action_success_measured",
        ],
        task_reports=reports,
    )
    save(data / "review.json", summary)
    (data / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    print(json.dumps({k: v for k, v in summary.items() if k != "task_reports"}), flush=True)


if __name__ == "__main__":
    main()
