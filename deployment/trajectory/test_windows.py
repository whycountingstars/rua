import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from windows import build_user_content, build_windows

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import pixel_hash, write_json, write_jsonl  # noqa: E402


class WindowInputTest(unittest.TestCase):
    def window(self, root):
        (root / "inputs").mkdir()
        rgb = np.zeros((12, 12, 3), dtype=np.uint8)
        path = root / "inputs/rgb.png"
        Image.fromarray(rgb).save(path)
        return dict(
            input=dict(
                target_id="can",
                frames=[
                    dict(
                        image=str(path),
                        pixel_sha256=pixel_hash(rgb),
                        camera="agentview",
                        relative_time_s=0,
                    )
                ],
                robot_states=[
                    dict(
                        time_from_window_start_s=0,
                        eef_position_world_m=[0, 0, 0.2],
                        eef_quaternion_xyzw=[0, 0, 0, 1],
                        gripper_qpos=[0.03, -0.03],
                        preceding_action=[0, 0, 0, 0, 0, 0, 1],
                        native_success=True,
                        contacts="TRUTH_CONTACT",
                        object_position_world_m="TRUTH_POSE",
                        collection_stage="TRUTH_STAGE",
                    )
                ],
            ),
            label=dict(answer=dict(state="held"), forbidden="TRUTH_LABEL"),
            annotation="NEVER_READ_THIS_LABEL.json",
        )

    def test_request_has_no_teacher_pose_contact_stage_or_completion(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self.window(Path(folder))
            first = build_user_content(window)
            changed = copy.deepcopy(window)
            changed["label"] = dict(answer=dict(state="supported"))
            second = build_user_content(changed)
            self.assertEqual(first, second)
            body = json.dumps(first)
            for forbidden in (
                "TRUTH_CONTACT",
                "TRUTH_POSE",
                "TRUTH_STAGE",
                "TRUTH_LABEL",
                "native_success",
                "collection_stage",
                "NEVER_READ_THIS_LABEL",
            ):
                self.assertNotIn(forbidden, body)

    def test_changed_rgb_and_label_directory_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = self.window(root)
            original = copy.deepcopy(window)
            window["input"]["frames"][0]["pixel_sha256"] = "mismatched"
            with self.assertRaises(ValueError):
                build_user_content(window)
            original["input"]["frames"][0]["image"] = str(root / "labels/preview.png")
            with self.assertRaises(ValueError):
                build_user_content(original)

    def test_embedded_images_are_data_not_label_or_path_text(self):
        with tempfile.TemporaryDirectory() as folder:
            window = self.window(Path(folder))
            content = build_user_content(window, embed_images=True)
            pictures = [c for c in content if c["type"] == "image_url"]
            self.assertEqual(len(pictures), 1)
            self.assertTrue(pictures[0]["image_url"]["url"].startswith("data:image/png;base64,"))
            self.assertNotIn("inputs/rgb", json.dumps(content))

    def test_uniform_grid_and_future_labels_do_not_affect_prefix_window(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = self.window(root)
            (root / "labels").mkdir()
            truth, manifest, robots = [], [], []
            for step in (0, 5, 7, 10, 15):
                truth.append(
                    dict(
                        control_step=step,
                        simulation_time_s=step * 0.05,
                        native_success=False,
                        temporal=dict(state="held", events=["lifted"] if step == 5 else []),
                    )
                )
                robots.append(
                    dict(
                        control_step=step,
                        simulation_time_s=step * 0.05,
                        **{
                            k: v
                            for k, v in window["input"]["robot_states"][0].items()
                            if k
                            not in (
                                "time_from_window_start_s",
                                "native_success",
                                "contacts",
                                "object_position_world_m",
                                "collection_stage",
                            )
                        },
                    )
                )
                for camera in ("agentview", "wrist"):
                    label_path = f"labels/{step}_{camera}.json"
                    write_json(root / label_path, dict(visible_pixels=100))
                    manifest.append(
                        dict(
                            sample_id=f"{step}_{camera}",
                            episode_id="episode",
                            split="train",
                            split_group="family",
                            annotation=label_path,
                            input=dict(
                                frame_id=step,
                                camera=camera,
                                target_id="can",
                                simulation_time_s=step * 0.05,
                                image="inputs/rgb.png",
                                pixel_sha256=window["input"]["frames"][0]["pixel_sha256"],
                            ),
                        )
                    )
            write_jsonl(root / "manifest.jsonl", manifest)
            write_jsonl(root / "truth.jsonl", truth)
            write_jsonl(root / "robot_stream.jsonl", robots)
            write_json(root / "config.json", dict(stride=5))

            def update_digest():
                write_json(
                    root / "audit.json",
                    dict(
                        missing_event_images=[],
                        input_truth_digest=hashlib.sha256(
                            (root / "truth.jsonl").read_bytes()
                        ).hexdigest(),
                    ),
                )

            update_digest()
            first = build_windows(root)[0]
            self.assertEqual({f["control_step"] for f in first["input"]["frames"]}, {0, 5, 10})
            self.assertEqual(first["label"]["answer"]["events"], ["lifted"])
            truth[-1]["temporal"] = dict(state="settled", events=["lost_grasp", "settled"])
            write_jsonl(root / "truth.jsonl", truth)
            update_digest()
            repeated = build_windows(root)[0]
            self.assertEqual(first, repeated)


if __name__ == "__main__":
    unittest.main()
