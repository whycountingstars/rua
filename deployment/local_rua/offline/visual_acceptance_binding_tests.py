import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from visual_acceptance_binding import inspect_frame, load_frame, seal_frame, sha256
from visual_acceptance_composite import composite_truth


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source, self.bound = self.root / "source", self.root / "bound"
        self.source.mkdir()
        self.rows = []
        for step in (0, 5):
            image = np.full((4, 4, 3), step, np.uint8)
            image_file = self.source / f"f{step}.png"
            geometry_file = self.source / f"f{step}.npz"
            Image.fromarray(image).save(image_file)
            np.savez_compressed(
                geometry_file,
                depth=np.ones((4, 4)) + step,
                intrinsic=np.eye(3),
                cam2world=np.eye(4),
            )
            row = dict(
                sample_id=f"sample{step}",
                case_id="case",
                step=step,
                camera="agentview",
                image=image_file.name,
                geometry=geometry_file.name,
                pixel_sha256=sha256(image.tobytes()),
                image_sha256=sha256(image_file.read_bytes()),
                gripper_qpos=[0.04, -0.04],
                eef_world_m=[0, 0, 0],
            )
            bound, _ = seal_frame(self.source, row, self.bound)
            self.rows.append(bound)

    def test_valid_frame_roundtrip(self):
        rgb, geometry = load_frame(
            self.bound,
            self.rows[0],
            expected_sample_id="sample0",
            expected_step=0,
            expected_camera="agentview",
        )
        self.assertEqual(rgb.shape, (4, 4, 3))
        np.testing.assert_array_equal(geometry["depth"], np.ones((4, 4)))

    def test_swap_geometry_rejected_by_digest(self):
        row = copy.deepcopy(self.rows[0])
        row["geometry"] = self.rows[1]["geometry"]
        with self.assertRaisesRegex(ValueError, "geometry_digest_mismatch"):
            load_frame(self.bound, row)

    def test_swap_geometry_even_with_changed_manifest_digest_rejected_by_identity(self):
        row = copy.deepcopy(self.rows[0])
        row["geometry"] = self.rows[1]["geometry"]
        row["geometry_sha256"] = self.rows[1]["geometry_sha256"]
        with self.assertRaisesRegex(ValueError, "geometry_sample_id_mismatch"):
            load_frame(self.bound, row)

    def test_request_identity_step_and_camera_checked(self):
        for field, expected in (("sample_id", "other"), ("step", 99), ("camera", "wrist")):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, f"request_{field}_mismatch"),
            ):
                load_frame(self.bound, self.rows[0], **{f"expected_{field}": expected})

    def test_modified_calibration_rejected(self):
        path = self.bound / self.rows[0]["geometry"]
        with np.load(path, allow_pickle=False) as archive:
            data = {key: archive[key] for key in archive.files}
        data["intrinsic"] = data["intrinsic"] * 2
        np.savez_compressed(path, **data)
        with self.assertRaisesRegex(ValueError, "geometry_digest_mismatch"):
            load_frame(self.bound, self.rows[0])

    def test_missing_binding_metadata_rejected(self):
        path = self.bound / self.rows[0]["geometry"]
        with np.load(path, allow_pickle=False) as archive:
            data = {key: archive[key] for key in archive.files if key != "camera"}
        np.savez_compressed(path, **data)
        row = {**self.rows[0], "geometry_sha256": sha256(path.read_bytes())}
        with self.assertRaisesRegex(ValueError, "geometry_fields_mismatch"):
            load_frame(self.bound, row)

    def test_truth_field_rejected_in_input(self):
        row = {**self.rows[0], "native_success": True}
        with self.assertRaisesRegex(ValueError, "unexpected_input_fields"):
            load_frame(self.bound, row)

    def test_geometry_shape_rejected(self):
        path = self.bound / self.rows[0]["geometry"]
        with np.load(path, allow_pickle=False) as archive:
            data = {key: archive[key] for key in archive.files}
        data["depth"] = np.ones((3, 4))
        np.savez_compressed(path, **data)
        row = {**self.rows[0], "geometry_sha256": sha256(path.read_bytes())}
        with self.assertRaisesRegex(ValueError, "depth_image_shape_mismatch"):
            load_frame(self.bound, row)

    def test_rejected_frame_keeps_unknown_record(self):
        row = {**self.rows[0], "geometry": self.rows[1]["geometry"]}
        result = inspect_frame(self.bound, row)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["sample_id"], row["sample_id"])
        self.assertTrue(result["retained_in_denominator"])
        self.assertNotIn("geometry", result)

    def test_missing_file_keeps_unknown_record(self):
        row = {**self.rows[0], "geometry": "missing.npz"}
        result = inspect_frame(self.bound, row)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["error_type"], "FileNotFoundError")

    def rewrite_geometry(self, mutate):
        path = self.bound / self.rows[0]["geometry"]
        with np.load(path, allow_pickle=False) as archive:
            data = {key: archive[key] for key in archive.files}
        mutate(data)
        np.savez_compressed(path, **data)
        return {**self.rows[0], "geometry_sha256": sha256(path.read_bytes())}

    def test_corrupt_zip_returns_unknown_with_matching_digest(self):
        path = self.bound / self.rows[0]["geometry"]
        path.write_bytes(b"PK\x03\x04broken archive")
        row = {**self.rows[0], "geometry_sha256": sha256(path.read_bytes())}
        result = inspect_frame(self.bound, row)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["error_type"], "BadZipFile")
        self.assertTrue(result["retained_in_denominator"])

    def test_collapsed_rotation_rejected(self):
        row = self.rewrite_geometry(
            lambda data: data["cam2world"].__setitem__((slice(0, 3), slice(0, 3)), 0)
        )
        self.assertEqual(inspect_frame(self.bound, row)["error"], "nonrigid_camera_rotation")

    def test_scaled_rotation_rejected(self):
        row = self.rewrite_geometry(
            lambda data: data["cam2world"].__setitem__((slice(0, 3), slice(0, 3)), np.eye(3) * 2)
        )
        self.assertEqual(inspect_frame(self.bound, row)["error"], "nonrigid_camera_rotation")

    def test_reflection_rejected(self):
        row = self.rewrite_geometry(lambda data: data["cam2world"].__setitem__((0, 0), -1))
        self.assertEqual(inspect_frame(self.bound, row)["error"], "improper_camera_rotation")

    def test_negative_focal_rejected(self):
        row = self.rewrite_geometry(lambda data: data["intrinsic"].__setitem__((0, 0), -1))
        self.assertEqual(inspect_frame(self.bound, row)["error"], "nonpositive_focal_length")

    def test_nonstandard_projective_intrinsic_rejected(self):
        row = self.rewrite_geometry(lambda data: data["intrinsic"].__setitem__((2, 0), 0.1))
        self.assertEqual(inspect_frame(self.bound, row)["error"], "invalid_intrinsic_last_row")


class CompositeTests(unittest.TestCase):
    def timeline(self):
        return [
            dict(
                step=step,
                goal_values=[True],
                objects={
                    "target": dict(
                        position_m=[0, 0, 1],
                        robot_contact=False,
                        nonrobot_contact=True,
                        linear_velocity_m_s=[0, 0, 0],
                        angular_velocity_rad_s=[0, 0, 0],
                    )
                },
            )
            for step in range(21)
        ]

    def test_relation_alone_cannot_pass_while_held(self):
        timeline = self.timeline()
        timeline[8]["objects"]["target"]["robot_contact"] = True
        result = composite_truth(timeline, 10, "target", 0)
        self.assertEqual(result["status"], "fail")
        self.assertIn("robot_contact_absent", result["reasons"])

    def test_stationary_start_is_not_completion(self):
        timeline = self.timeline()
        timeline[3]["goal_values"] = [False]
        self.assertEqual(composite_truth(timeline, 10, "target", 0)["status"], "fail")

    def test_no_future_or_ever_success_accumulation(self):
        timeline = self.timeline()
        initial = composite_truth(timeline, 10, "target", 0)
        self.assertEqual(initial["status"], "pass")
        timeline[12]["goal_values"] = [False]
        self.assertEqual(composite_truth(timeline, 10, "target", 0), initial)
        self.assertEqual(composite_truth(timeline, 15, "target", 0)["status"], "fail")

    def test_past_history_gap_rejected(self):
        timeline = self.timeline()
        timeline[4]["step"] = 999
        with self.assertRaisesRegex(ValueError, "timeline_gap"):
            composite_truth(timeline, 10, "target", 0)

    def test_insufficient_history_unknown(self):
        self.assertEqual(composite_truth(self.timeline(), 5, "target", 0)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
