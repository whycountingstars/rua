import copy
import math
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Frame:
    episode_id: str
    camera: str
    frame_id: int
    captured_s: float
    pixel_sha256: str
    target_id: str
    payload: object


class LatestFrameWorker:
    def __init__(self, infer, max_age_s=0.2, clock=time.monotonic):
        if max_age_s <= 0:
            raise ValueError("max_age_s must be positive")
        self.infer, self.max_age_s, self.clock = infer, max_age_s, clock
        self.condition = threading.Condition()
        self.pending = self.latest = self.latest_submitted = None
        self.closed = False
        self.error = None
        self.counts = dict(submitted=0, completed=0, dropped_pending=0, rejected_stale=0)
        self.thread = threading.Thread(target=self._run, name="A-latest-frame", daemon=True)
        self.thread.start()

    def submit(self, frame):
        now = self.clock()
        if not math.isfinite(frame.captured_s) or frame.captured_s > now:
            raise ValueError("Capture time must use the worker's monotonic clock")
        with self.condition:
            if self.closed:
                raise RuntimeError("Worker closed")
            previous = self.latest_submitted
            if previous is not None and (frame.episode_id, frame.camera, frame.target_id) != (
                previous.episode_id,
                previous.camera,
                previous.target_id,
            ):
                raise ValueError("Use an independent worker for each episode/camera/target")
            if previous is not None and (
                frame.frame_id <= previous.frame_id or frame.captured_s < previous.captured_s
            ):
                raise ValueError("Out-of-order input frame")
            if self.pending is not None:
                self.counts["dropped_pending"] += 1
            self.pending = frame
            self.latest_submitted = frame
            self.counts["submitted"] += 1
            self.condition.notify_all()

    def snapshot(self):
        with self.condition:
            if self.latest is None:
                return dict(
                    status="unknown", reason="no_valid_result", error=self.error, actionable=False
                )
            row = copy.deepcopy(self.latest)
        age = self.clock() - row["captured_s"]
        if age < 0 or age > self.max_age_s:
            return dict(
                status="unknown",
                reason="stale",
                age_s=age,
                frame_id=row["frame_id"],
                actionable=False,
            )
        row.update(age_s=age, actionable=False)
        return row

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.pending is not None)
                if self.closed:
                    return
                frame, self.pending = self.pending, None
            start = self.clock()
            try:
                result = self.infer(frame)
                if not isinstance(result, dict):
                    raise ValueError("Model must return a structured observation")
                if result.get("pixel_sha256") != frame.pixel_sha256:
                    raise ValueError("Model result belongs to another frame")
                if result.get("target_id") != frame.target_id:
                    raise ValueError("Model result belongs to another target")
                now = self.clock()
                if now - frame.captured_s > self.max_age_s:
                    with self.condition:
                        self.counts["rejected_stale"] += 1
                    continue
                row = dict(
                    status="observation",
                    episode_id=frame.episode_id,
                    camera=frame.camera,
                    frame_id=frame.frame_id,
                    captured_s=frame.captured_s,
                    ready_s=now,
                    inference_s=now - start,
                    observation=copy.deepcopy(result),
                    identity_verified=False,
                    actionable=False,
                )
                with self.condition:
                    self.latest = row
                    self.counts["completed"] += 1
                    self.condition.notify_all()
            except Exception as exc:
                with self.condition:
                    self.error = type(exc).__name__ + ": " + str(exc)
                    self.condition.notify_all()

    def close(self, timeout_s=5):
        with self.condition:
            self.closed = True
            self.pending = None
            self.condition.notify_all()
        self.thread.join(timeout_s)
        return not self.thread.is_alive()
