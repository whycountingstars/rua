import time

import cv2
import numpy as np


class SparseTargetTracker:
    def __init__(self, min_points=4, max_fb_error_px=1.5, max_gap_s=0.6):
        self.min_points, self.max_fb_error_px = min_points, max_fb_error_px
        self.max_gap_s = max_gap_s
        self.previous_gray = self.points = self.anchor = None
        self.previous_time = None
        self.active = False

    def initialize(self, image, anchor_xy, bbox_xyxy, timestamp_s, allowed_mask=None):
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        height, width = gray.shape
        if not np.isfinite([*anchor_xy, *bbox_xyxy, timestamp_s]).all():
            raise ValueError("Nonfinite tracker seed or timestamp")
        x0, y0, x1, y1 = bbox_xyxy
        if not (
            0 <= x0 < x1 <= width
            and 0 <= y0 < y1 <= height
            and 0 <= anchor_xy[0] < width
            and 0 <= anchor_xy[1] < height
        ):
            raise ValueError("Invalid seed point or box bounds")
        mask = np.zeros_like(gray)
        mask[
            max(0, int(y0)) : min(height, int(np.ceil(y1))),
            max(0, int(x0)) : min(width, int(np.ceil(x1))),
        ] = 255
        if allowed_mask is not None:
            mask[~np.asarray(allowed_mask, dtype=bool)] = 0
        points = cv2.goodFeaturesToTrack(
            gray, maxCorners=40, qualityLevel=0.01, minDistance=2, mask=mask, blockSize=3
        )
        self.previous_gray, self.previous_time = gray, float(timestamp_s)
        self.anchor = np.array(anchor_xy, dtype=np.float32)
        self.points = points
        self.active = points is not None and len(points) >= self.min_points
        return dict(
            status="initialized" if self.active else "unknown",
            feature_points=0 if points is None else len(points),
            identity_verified=False,
        )

    def update(self, image, timestamp_s):
        start = time.perf_counter()
        if (
            not np.isfinite(timestamp_s)
            or self.previous_time is None
            or timestamp_s <= self.previous_time
        ):
            raise ValueError("Tracker requires increasing capture timestamps")
        if timestamp_s - self.previous_time > self.max_gap_s:
            self.active = False
        if not self.active:
            self.previous_time = timestamp_s
            return dict(
                status="unknown",
                reason="lost_or_stale",
                wall_s=time.perf_counter() - start,
                identity_verified=False,
            )
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        if gray.shape != self.previous_gray.shape:
            self.active = False
            self.previous_time = timestamp_s
            return dict(
                status="unknown",
                reason="camera_shape_changed",
                wall_s=time.perf_counter() - start,
                identity_verified=False,
            )
        following, forward_ok, _ = cv2.calcOpticalFlowPyrLK(
            self.previous_gray, gray, self.points, None, winSize=(15, 15), maxLevel=3
        )
        if following is None:
            self.active = False
            return dict(
                status="unknown",
                reason="flow_failed",
                wall_s=time.perf_counter() - start,
                identity_verified=False,
            )
        backward, backward_ok, _ = cv2.calcOpticalFlowPyrLK(
            gray, self.previous_gray, following, None, winSize=(15, 15), maxLevel=3
        )
        if backward is None:
            self.active = False
            return dict(
                status="unknown",
                reason="reverse_flow_failed",
                wall_s=time.perf_counter() - start,
                identity_verified=False,
            )
        error = np.linalg.norm(backward.reshape(-1, 2) - self.points.reshape(-1, 2), axis=1)
        valid = (
            (forward_ok.ravel() > 0) & (backward_ok.ravel() > 0) & (error <= self.max_fb_error_px)
        )
        previous = self.points.reshape(-1, 2)[valid]
        current = following.reshape(-1, 2)[valid]
        height, width = gray.shape
        if len(current) >= self.min_points:
            delta = np.median(current - previous, axis=0)
            residual = np.linalg.norm((current - previous) - delta, axis=1)
            stable = residual <= 2.0
            previous, current = previous[stable], current[stable]
            if len(current) >= self.min_points:
                self.anchor += np.median(current - previous, axis=0)
        self.active = (
            len(current) >= self.min_points
            and 0 <= self.anchor[0] < width
            and 0 <= self.anchor[1] < height
        )
        self.points = current.reshape(-1, 1, 2)
        self.previous_gray, self.previous_time = gray, float(timestamp_s)
        return dict(
            status="tracked" if self.active else "unknown",
            anchor_xy_px=self.anchor.tolist() if self.active else None,
            feature_points=len(current),
            wall_s=time.perf_counter() - start,
            identity_verified=False,
            uncertainty_calibrated=False,
        )
