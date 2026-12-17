import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch
from PIL import Image


def load_predictor():
    path = Path(__file__).with_name("part_train.py")
    spec = importlib.util.spec_from_file_location("part_train_contract_subject", path)
    module = importlib.util.module_from_spec(spec)
    stub = SimpleNamespace(YOLO=None, settings=None)
    with patch.dict(sys.modules, {"ultralytics": stub}):
        spec.loader.exec_module(module)
    return module


class PartPredictionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.subject = load_predictor()

    def fixture(self, root):
        rgb = np.zeros((16, 16, 3), dtype=np.uint8)
        rgb[:, :, 0] = 50
        image = root / "image.png"
        Image.fromarray(rgb).save(image)
        return {
            "file": image.name,
            "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
            "pixel_sha256": hashlib.sha256(rgb.tobytes()).hexdigest(),
            "image_id": 1,
        }

    def test_segmentation_anchor_stays_on_ring_instead_of_bbox_center(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row = self.fixture(root)
            mask = np.zeros((16, 16), dtype=np.float32)
            mask[2:14, 2:14] = 1
            mask[5:11, 5:11] = 0
            result = SimpleNamespace(
                boxes=SimpleNamespace(
                    xyxy=torch.tensor([[2, 2, 14, 14]]),
                    conf=torch.tensor([0.9]),
                    cls=torch.tensor([0]),
                ),
                masks=SimpleNamespace(data=torch.tensor(mask[None])),
            )

            def infer(bgr, **kwargs):
                self.assertEqual(int(bgr[0, 0, 2]), 50)
                self.assertEqual(int(bgr[0, 0, 0]), 0)
                return [result]

            model = SimpleNamespace(names={0: "mug:handle"}, predict=infer)
            with patch.object(torch.cuda, "synchronize"):
                self.subject.predict(model, root, [row], root / "out")
            prediction = json.loads((root / "out/predictions.jsonl").read_text())
            x, y = prediction["point_xy"]
            self.assertEqual(mask[y, x], 1)
            self.assertEqual(mask[8, 8], 0)

    def test_partial_detections_are_not_retained_after_same_image_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row = self.fixture(root)
            result = SimpleNamespace(
                boxes=SimpleNamespace(
                    xyxy=torch.tensor([[1, 1, 3, 3], [4, 4, 6, 6]]),
                    conf=torch.tensor([0.9, 0.8]),
                    cls=torch.tensor([0, 1]),
                ),
                masks=None,
            )
            model = SimpleNamespace(names={0: "mug:handle"}, predict=lambda *a, **k: [result])
            with patch.object(torch.cuda, "synchronize"):
                self.subject.predict(model, root, [row], root / "out")
            self.assertEqual((root / "out/predictions.jsonl").read_text(), "")
            attempt = json.loads((root / "out/attempts.jsonl").read_text())
            self.assertEqual(attempt["status"], "failed")
            self.assertEqual(attempt["error_type"], "KeyError")

    def test_image_digest_mismatch_rejects_before_model_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row = self.fixture(root)
            row["sha256"] = "wrong"
            model = SimpleNamespace(predict=lambda *a: self.fail("No inference allowed"))
            with self.assertRaisesRegex(ValueError, "bytes digest mismatch"):
                self.subject.predict(model, root, [row], root / "out")


if __name__ == "__main__":
    unittest.main()
