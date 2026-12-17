import ast
import hashlib
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).absolute().parents[2]


class OnnxLocator:
    def __init__(self, checkpoint, sha256, dependency_path=None):
        if dependency_path is not None:
            sys.path.insert(0, str(dependency_path))
        import onnxruntime as ort

        path = Path(checkpoint)
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
            raise ValueError("ONNX integrity mismatch")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.names = ast.literal_eval(self.session.get_modelmeta().custom_metadata_map["names"])
        self.sha256 = sha256
        self.session.run(None, {self.input_name: np.zeros((1, 3, 640, 640), np.float32)})

    def observe(self, rgb, frame_id, captured_s):
        if rgb.shape != (640, 640, 3) or rgb.dtype != np.uint8:
            raise ValueError("ONNX locator expects unchanged 640-square uint8 RGB")
        started = time.monotonic()
        tensor = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32) / 255
        output, proto = self.session.run(None, {self.input_name: tensor})
        forward_done = time.monotonic()
        candidates = output[0].T
        count = len(self.names)
        scores = candidates[:, 4 : 4 + count]
        categories = scores.argmax(axis=1)
        confidences = scores.max(axis=1)
        keep = confidences >= 0.01
        candidates, categories, confidences = candidates[keep], categories[keep], confidences[keep]
        boxes = candidates[:, :4].copy()
        boxes[:, :2] -= boxes[:, 2:] / 2
        xywh = boxes.copy()
        boxes[:, 2:] += boxes[:, :2]
        offset_boxes = xywh.copy()
        offset_boxes[:, :2] += categories[:, None] * 7680
        indices = cv2.dnn.NMSBoxes(offset_boxes.tolist(), confidences.tolist(), 0.01, 0.7)
        indices = np.asarray(indices, dtype=int).ravel()[:300]
        detections = []
        for index in indices:
            coefficients = candidates[index, 4 + count :]
            logits = (coefficients @ proto[0].reshape(32, -1)).reshape(proto.shape[-2:])
            logits = cv2.resize(logits, (640, 640), interpolation=cv2.INTER_LINEAR)
            box = np.clip(boxes[index], 0, 640)
            mask = logits > 0
            xs, ys = np.arange(640), np.arange(640)
            mask &= (xs[None, :] >= box[0]) & (xs[None, :] < box[2])
            mask &= (ys[:, None] >= box[1]) & (ys[:, None] < box[3])
            if not mask.any():
                continue
            distance = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)[
                1:-1, 1:-1
            ]
            y, x = np.unravel_index(distance.argmax(), distance.shape)
            detections.append(
                dict(
                    category=self.names[int(categories[index])],
                    confidence=float(confidences[index]),
                    bbox_xyxy=box.tolist(),
                    anchor_xy=[int(x), int(y)],
                )
            )
        finished = time.monotonic()
        return dict(
            frame_id=frame_id,
            pixel_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
            original_pixel_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
            captured_s=captured_s,
            ready_s=finished,
            model_pipeline_s=finished - started,
            forward_s=forward_done - started,
            rpc_s=0.0,
            detections=detections,
            checkpoint_sha256=self.sha256,
            source="local_onnx_cpu",
            width=640,
            height=640,
        )
