import copy
import gzip
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class PairedInputs(unittest.TestCase):
    def test_fixed_inputs_are_identical_and_without_truth(self):
        original = json.loads((ROOT / "runs/B_plan_20261203/plan.json").read_text())
        current = json.loads((ROOT / "runs/B2_plan_20261203/plan.json").read_text())
        self.assertEqual(original["samples"], current["samples"])
        packed = json.loads(
            gzip.decompress((ROOT / "runs/B_plan_20261203/visual_bundle.json.gz").read_bytes())
        )
        jobs = [j for j in packed["jobs"] if j["temperature"] == 0]
        self.assertEqual(
            [s["sample_id"] for s in original["samples"]], [j["sample_id"] for j in jobs]
        )
        for job in jobs:
            body = copy.deepcopy(job["body"])
            self.assertEqual(set(body["messages"][0]["content"][0]), {"type", "text"})
            self.assertEqual(set(body["messages"][0]["content"][1]), {"type", "image_url"})
            encoded = json.dumps(body)
            self.assertNotIn("annotation", encoded)
            self.assertNotIn('bbox_xyxy_norm": [', encoded)
            self.assertNotIn("visible_pixels", encoded)

    def test_shared_processor_evidence_and_weight_separation(self):
        compare = json.loads((ROOT / "runs/B2_plan_20261203/metadata_comparison.json").read_text())
        self.assertTrue(compare["shared_processor_possible"])
        root = ROOT / "runs/B2_base_metadata_20261203"
        manifest = json.loads((root / "manifest.json").read_text())
        self.assertEqual(manifest["revision"], "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a")
        for row in manifest["files"]:
            if row["name"].endswith(".safetensors"):
                self.assertIsNotNone(row["sha256"])
            elif row["name"] != "model.safetensors.index.json":
                left = hashlib.sha256((root / row["name"]).read_bytes()).hexdigest()
                right = hashlib.sha256(
                    (ROOT / "deployment/coder4b" / row["name"]).read_bytes()
                ).hexdigest()
                self.assertEqual(left, right)

    def test_localization_condition_removes_supplied_pixel(self):
        bundle = json.loads(
            gzip.decompress((ROOT / "runs/B2_plan_20261203/historical_prompt.json.gz").read_bytes())
        )
        self.assertIn("near row 450,col 430", bundle["original_text"])
        self.assertNotIn("near row 450,col 430", bundle["localization_text"])
        self.assertNotIn("Current robot state: State(", bundle["localization_text"])
        self.assertIn("SAM3/segment is unavailable", bundle["localization_text"])
        self.assertEqual(set(bundle["images"]), {"agentview.png", "wrist.png"})


if __name__ == "__main__":
    unittest.main()
