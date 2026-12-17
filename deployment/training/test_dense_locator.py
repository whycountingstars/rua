import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from dense_device_guard import parse_arguments
from dense_locator import decode_dense, dense_targets
from dense_locator_run import Frames
from reliability_small_audit import geometry

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "trajectory"))
from layout import perturb_layout  # noqa: E402


class DenseTests(unittest.TestCase):
    def test_launcher_and_training_output_paths_are_separate(self):
        args, rest = parse_arguments(
            [
                "--pci",
                "3D",
                "--out",
                "device.json",
                "--program",
                "train.py",
                "--",
                "--out",
                "training",
                "--data",
                "dataset",
            ]
        )
        self.assertEqual(str(args.out), "device.json")
        self.assertEqual(rest, ["--out", "training", "--data", "dataset"])

    def test_single_pixel_and_disconnected_instance_survive_supervision(self):
        mask = np.zeros((16, 20), np.uint16)
        mask[3, 4] = 7
        mask[8:11, 13:17] = 9
        mask[1, 19] = 9
        labels, weight = dense_targets(
            mask, [dict(mask_id=7, class_id=2), dict(mask_id=9, class_id=4)]
        )
        self.assertEqual(labels[3, 4], 3)
        self.assertEqual(labels[1, 19], 5)
        self.assertEqual(int((labels == 5).sum()), 13)
        self.assertGreater(weight[3, 4], weight[0, 0])
        self.assertFalse(geometry(mask == 7)["polygon_trainable"])

    def test_dense_decoding_never_reads_instance_map_and_respects_original_pixels(self):
        logits = torch.full((3, 12, 19), -10.0)
        logits[0] = 10
        logits[0, 4, 18] = -10
        logits[2, 4, 18] = 30
        detections = decode_dense(logits, ["a", "b"], 0.85)
        self.assertEqual(len(detections), 1)
        self.assertEqual(detections[0]["category"], "b")
        self.assertEqual(detections[0]["anchor_xy"], [18, 4])
        self.assertEqual(detections[0]["bbox_xyxy"], [18, 4, 19, 5])
        self.assertEqual(decode_dense(logits[:1], [], 0.5), [])

    def test_train_loader_rejects_holdout(self):
        for split in ["validation", "test"]:
            with self.assertRaises(ValueError):
                Frames(Path("unused"), [dict(split=split)])

    def test_layout_changes_positions_within_bounds_and_preserves_height_rotation(self):
        before = {f"a_{i}": np.array([0.2 * i, 0.0, 0.3, 1, 0, 0, 0]) for i in range(4)}
        current = {k: v.copy() for k, v in before.items()}
        env = SimpleNamespace(
            env=SimpleNamespace(objects_dict={k: SimpleNamespace(joints=[k]) for k in before}),
            sim=SimpleNamespace(
                data=SimpleNamespace(
                    get_joint_qpos=lambda name: current[name],
                    set_joint_qpos=lambda name, value: current.__setitem__(name, value),
                ),
                forward=lambda: None,
            ),
        )
        report = perturb_layout(env, 131)
        self.assertEqual(len(report["objects"]), 4)
        for name in current:
            distance = np.linalg.norm(current[name][:2] - before[name][:2])
            self.assertGreaterEqual(distance, 0.025 - 1e-9)
            self.assertLessEqual(distance, 0.05 + 1e-9)
            np.testing.assert_equal(current[name][2:], before[name][2:])


if __name__ == "__main__":
    unittest.main()
