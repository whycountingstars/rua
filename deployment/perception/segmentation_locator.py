import hashlib
import math
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class TargetQuery:
    target_id: str
    category: str
    ordinal_from_left: int | None = None


def resolve_detection(detections, query, threshold):
    if not query.target_id or not query.category:
        raise ValueError("Explicit target identifier and visual category required")
    if query.ordinal_from_left is not None and (
        isinstance(query.ordinal_from_left, bool)
        or not isinstance(query.ordinal_from_left, int)
        or query.ordinal_from_left < 0
    ):
        raise ValueError("Ordinal must be a nonnegative integer or None")
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Invalid confidence threshold")
    candidates = [
        row
        for row in detections
        if row["category"] == query.category and row["confidence"] >= threshold
    ]
    candidates.sort(
        key=lambda row: (row["bbox_xyxy"][0] + row["bbox_xyxy"][2], row["bbox_xyxy"][1])
    )
    if query.ordinal_from_left is None:
        return candidates[0] if len(candidates) == 1 else None
    return (
        candidates[query.ordinal_from_left] if query.ordinal_from_left < len(candidates) else None
    )


class SegmentationLocator:
    def __init__(self, checkpoint, checkpoint_sha256, threshold, device=0):
        from ultralytics import YOLO

        checkpoint = Path(checkpoint)
        if hashlib.sha256(checkpoint.read_bytes()).hexdigest() != checkpoint_sha256:
            raise ValueError("Checkpoint integrity mismatch")
        self.model = YOLO(str(checkpoint))
        self.checkpoint_sha256 = checkpoint_sha256
        self.threshold = threshold
        self.device = device

    def observe(self, rgb, frame_id, captured_at_monotonic):
        if (
            not isinstance(frame_id, str)
            or not frame_id
            or not math.isfinite(captured_at_monotonic)
        ):
            raise ValueError("Frame identifier and finite capture timestamp required")
        if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] != 3:
            raise ValueError("Expected HWC uint8 RGB")
        rgb = np.ascontiguousarray(rgb)
        digest = hashlib.sha256(rgb.tobytes()).hexdigest()
        started = time.perf_counter()
        result = self.model.predict(
            rgb[:, :, ::-1].copy(),
            conf=0.01,
            iou=0.7,
            imgsz=640,
            device=self.device,
            retina_masks=True,
            verbose=False,
        )[0]
        detections = []
        if result.masks is not None:
            masks = result.masks.data.cpu().numpy()
            boxes = result.boxes.xyxy.cpu().numpy()
            categories = result.boxes.cls.cpu().numpy().astype(int)
            confidences = result.boxes.conf.cpu().numpy()
            for mask, box, category, confidence in zip(
                masks, boxes, categories, confidences, strict=True
            ):
                mask = (
                    cv2.resize(mask, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST)
                    > 0.5
                )
                if not mask.any():
                    continue
                distance = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)[
                    1:-1, 1:-1
                ]
                y, x = np.unravel_index(distance.argmax(), distance.shape)
                detections.append(
                    dict(
                        category=result.names[int(category)],
                        confidence=float(confidence),
                        bbox_xyxy=box.tolist(),
                        anchor_xy=[int(x), int(y)],
                    )
                )
        return dict(
            schema="rua.segmentation.observation.v1",
            frame_id=frame_id,
            captured_at_monotonic=captured_at_monotonic,
            pixel_sha256=digest,
            width=rgb.shape[1],
            height=rgb.shape[0],
            detections=detections,
            checkpoint_sha256=self.checkpoint_sha256,
            model_pipeline_s=time.perf_counter() - started,
        )

    def select(self, observation, query, expected_frame_id, expected_pixel_sha256):
        if (
            observation["frame_id"] != expected_frame_id
            or observation["pixel_sha256"] != expected_pixel_sha256
            or observation["checkpoint_sha256"] != self.checkpoint_sha256
        ):
            raise ValueError("Frame, image or model binding mismatch")
        chosen = resolve_detection(observation["detections"], query, self.threshold)
        selection = dict(
            target_id=query.target_id,
            visibility="unknown",
            bbox_xyxy_norm=None,
            anchor_xy_norm=None,
        )
        if chosen is not None:
            width, height = observation["width"], observation["height"]
            x, y = chosen["anchor_xy"]
            selection.update(
                visibility="visible",
                anchor_xy_norm=[x / (width - 1), y / (height - 1)],
                bbox_xyxy_norm=[
                    v / (width if i % 2 == 0 else height) for i, v in enumerate(chosen["bbox_xyxy"])
                ],
            )
        return dict(
            frame_id=observation["frame_id"],
            pixel_sha256=observation["pixel_sha256"],
            selection=selection,
            captured_at_monotonic=observation["captured_at_monotonic"],
            identity_verified=False,
            actionable=False,
            source="learned_segmentation",
            checkpoint_sha256=self.checkpoint_sha256,
        )
