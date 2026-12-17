import copy
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from dataset import absent_target, mask_geometry, pixel_hash, validate_groups, write_json
from evaluate import evaluate, score_selection
from export_sft import export_records
from PIL import Image
from predict import build_request


class PerceptionEvaluationTest(unittest.TestCase):
    def test_negative_query_avoids_visible_semantic_alias(self):
        self.assertEqual(absent_target(["alphabet_soup_1", "basket_1"]), "coffee_mug_1")
        self.assertEqual(absent_target(["white_mug_1", "yellow_cup_1"]), "banana_1")
        self.assertEqual(absent_target(["white_mug_1", "banana_2"]), "tennis_ball_1")
        self.assertIsNone(absent_target(["white_mug_1", "banana_2", "red_ball_1"]))

    def setUp(self):
        self.mask = np.zeros((12, 12), dtype=bool)
        self.mask[2:6, 3:8] = True
        box, point = mask_geometry(self.mask)
        self.label = dict(
            target_id="can",
            in_scene=True,
            bbox_xyxy_norm=box,
            anchor_xy_norm=point,
            visible_pixels=int(self.mask.sum()),
        )
        self.good = {k: self.label[k] for k in ("target_id", "bbox_xyxy_norm", "anchor_xy_norm")}
        self.good["visibility"] = "visible"

    def test_valid_json_can_still_select_background(self):
        bad = dict(
            target_id="can",
            visibility="visible",
            bbox_xyxy_norm=[0.7, 0.7, 0.9, 0.9],
            anchor_xy_norm=[0.8, 0.8],
        )
        result = score_selection(bad, self.label, self.mask)
        self.assertTrue(result["format_valid"])
        self.assertFalse(result["semantic_correct"])
        self.assertEqual(result["bbox_iou"], 0)

    def test_mask_anchor_and_identity(self):
        self.assertTrue(score_selection(self.good, self.label, self.mask)["anchor_on_target"])
        wrong = {**self.good, "target_id": "other"}
        self.assertFalse(score_selection(wrong, self.label, self.mask)["semantic_correct"])
        self.assertFalse(score_selection(wrong, self.label, self.mask)["anchor_on_target"])

    def test_strict_format_and_unsupported_numbers(self):
        for invalid in (
            "```json\n" + json.dumps(self.good) + "\n```",
            {**self.good, "xyz": [1, 2, 3]},
            {**self.good, "anchor_xy_norm": [float("nan"), 0.3]},
        ):
            self.assertFalse(score_selection(invalid, self.label, self.mask)["format_valid"])

    def test_absence_is_different_from_occlusion(self):
        mask = np.zeros_like(self.mask)
        absent = dict(target_id="can", in_scene=False)
        refusal = dict(
            target_id="can", visibility="absent", bbox_xyxy_norm=None, anchor_xy_norm=None
        )
        self.assertTrue(score_selection(refusal, absent, mask)["semantic_correct"])
        self.assertFalse(score_selection(refusal, self.label, mask)["semantic_correct"])
        self.assertTrue(score_selection(self.good, absent, mask)["false_visible"])

    def test_trajectory_and_duplicate_image_leakage(self):
        first = dict(
            sample_id="a", split_group="episode", split="train", input=dict(pixel_sha256="same")
        )
        for change in (
            {"sample_id": "b", "split": "test"},
            {"sample_id": "b", "split": "test", "split_group": "other"},
        ):
            with self.assertRaises(ValueError):
                validate_groups([first, {**first, **change}])

    def make_dataset(self, root):
        (root / "inputs").mkdir()
        (root / "labels").mkdir()
        rgb = np.zeros((12, 12, 3), dtype=np.uint8)
        Image.fromarray(rgb).save(root / "inputs/rgb.png")
        digest = pixel_hash(rgb)
        np.savez_compressed(root / "labels/mask.npz", mask=self.mask)
        write_json(
            root / "labels/label.json",
            dict(
                **self.label,
                visibility="visible",
                mask="labels/mask.npz",
                pixel_sha256=digest,
                object_pose="SECRET_TRUTH",
                native_success=True,
            ),
        )
        write_json(
            root / "inputs/geometry.json",
            dict(
                intrinsic_K=np.eye(3).tolist(),
                extrinsic_cam2world=np.eye(4).tolist(),
                eef_pos_world_m=[0, 0, 0],
                eef_quat_xyzw=[0, 0, 0, 1],
            ),
        )
        np.savez_compressed(root / "inputs/depth.npz", depth_m=np.ones((12, 12)))
        return dict(
            sample_id="sample",
            split_group="family",
            split="train",
            input=dict(
                image="inputs/rgb.png",
                target_id="can",
                query="soup can",
                pixel_sha256=digest,
                geometry="inputs/geometry.json",
                depth="inputs/depth.npz",
            ),
            annotation="labels/label.json",
        )

    def test_model_request_excludes_truth_and_checks_image_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sample = self.make_dataset(root)
            (root / sample["annotation"]).unlink()
            body = json.dumps(build_request(root, sample))
            for forbidden in ("SECRET_TRUTH", "object_pose", "native_success", "labels/"):
                self.assertNotIn(forbidden, body)
            altered = copy.deepcopy(sample)
            altered["input"]["image"] = "labels/rgb.png"
            with self.assertRaises(ValueError):
                build_request(root, altered)

    def test_missing_prediction_and_mismatched_frame(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sample = self.make_dataset(root)
            report = evaluate(root, [sample], [])
            self.assertEqual(report["missing_samples"], 1)
            self.assertEqual(report["semantic_correct_rate"], 0)
            prediction = dict(sample_id="sample", pixel_sha256="wrong", selection=self.good)
            with self.assertRaises(ValueError):
                evaluate(root, [sample], [prediction])

    def test_geometry_is_only_exposed_for_correct_target_pixels(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sample = self.make_dataset(root)
            prediction = dict(
                sample_id="sample",
                pixel_sha256=sample["input"]["pixel_sha256"],
                selection=self.good,
            )
            details = evaluate(root, [sample], [prediction])["details"][0]
            self.assertIn("verified_surface_point_world_m", details)
            prediction["selection"] = {
                **self.good,
                "anchor_xy_norm": [0.8, 0.8],
                "bbox_xyxy_norm": [0.7, 0.7, 0.9, 0.9],
            }
            details = evaluate(root, [sample], [prediction])["details"][0]
            self.assertNotIn("verified_surface_point_world_m", details)

    def test_sft_export_excludes_test_and_keeps_truth_out_of_user_input(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sample = self.make_dataset(root)
            self.assertEqual(export_records(root, [sample], "test"), [])
            exported = export_records(root, [sample], "train")
            self.assertEqual(len(exported), 1)
            user, assistant = exported[0]["messages"]
            self.assertNotIn("SECRET_TRUTH", json.dumps(user))
            answer = json.loads(assistant["content"][0]["text"])
            self.assertEqual(set(answer), set(self.good))
            self.assertEqual(answer["target_id"], "can")


if __name__ == "__main__":
    unittest.main()
