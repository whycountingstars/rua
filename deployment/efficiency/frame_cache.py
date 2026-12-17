import copy
import hashlib
import json


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


class FrameCache:
    def __init__(self):
        self.entries = {}
        self.hits = self.misses = 0

    def query(self, frame, request, infer):
        required = {
            "episode_id",
            "camera",
            "frame_id",
            "pixel_sha256",
            "geometry_sha256",
            "robot_state_sha256",
        }
        if set(frame) != required or any(v is None for v in frame.values()):
            raise ValueError(
                "Cache requires complete frame, calibration and robot-state provenance"
            )
        if request.get("temperature") != 0:
            raise ValueError("Do not reuse stochastic model samples as independent observations")
        if not {"target_id", "model_revision", "prompt", "image_order"}.issubset(request):
            raise ValueError(
                "Cache request must bind target, model revision and full prompt/layout"
            )
        key = digest([frame, request])
        if key in self.entries:
            self.hits += 1
            return copy.deepcopy(self.entries[key]), dict(cache_hit=True, model_request_sent=False)
        self.misses += 1
        response = infer()
        if not isinstance(response, dict) or response.get("error"):
            return response, dict(cache_hit=False, model_request_sent=True)
        self.entries[key] = copy.deepcopy(response)
        return response, dict(cache_hit=False, model_request_sent=True)

    def clear(self):
        self.entries.clear()
