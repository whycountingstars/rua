import unittest

from frame_cache import FrameCache


class FrameCacheTest(unittest.TestCase):
    def setUp(self):
        self.frame = dict(
            episode_id="a",
            camera="agentview",
            frame_id=0,
            pixel_sha256="rgb",
            geometry_sha256="calibration",
            robot_state_sha256="eef",
        )
        self.request = dict(
            target_id="can",
            model_revision="r1",
            temperature=0,
            prompt="locate",
            image_order="text_image",
        )

    def test_exact_reuse_does_not_create_verified_identity_or_duplicate_usage(self):
        cache = FrameCache()
        calls = []

        def infer():
            calls.append(1)
            return dict(
                selection={"visibility": "unknown"},
                identity_verified=False,
                usage={"prompt_tokens": 100, "completion_tokens": 20},
            )

        first, _ = cache.query(self.frame, self.request, infer)
        first["selection"]["visibility"] = "mutated"
        second, receipt = cache.query(self.frame, self.request, infer)
        self.assertEqual(len(calls), 1)
        self.assertFalse(receipt["model_request_sent"])
        self.assertFalse(second["identity_verified"])
        self.assertEqual(second["selection"]["visibility"], "unknown")

    def test_motion_camera_geometry_model_and_prompt_invalidate(self):
        cache = FrameCache()
        calls = []

        def infer():
            calls.append(1)
            return {"selection": "candidate"}

        cache.query(self.frame, self.request, infer)
        for key in self.frame:
            cache.query({**self.frame, key: str(self.frame[key]) + "new"}, self.request, infer)
        for key in ("model_revision", "prompt", "target_id"):
            cache.query(self.frame, {**self.request, key: "new"}, infer)
        self.assertEqual(len(calls), 10)

    def test_errors_and_missing_provenance_are_not_reused(self):
        cache = FrameCache()
        with self.assertRaises(ValueError):
            cache.query({"camera": "agentview"}, self.request, lambda: {})
        with self.assertRaises(ValueError):
            cache.query(self.frame, {**self.request, "temperature": 1}, lambda: {})
        for _ in range(2):
            cache.query(self.frame, self.request, lambda: {"error": "timeout"})
        self.assertEqual(cache.hits, 0)


if __name__ == "__main__":
    unittest.main()
