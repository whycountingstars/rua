import hashlib
import io
import time

import numpy as np
import requests
from PIL import Image


class LocatorClient:
    def __init__(self, endpoint, checkpoint_sha256):
        self.endpoint = endpoint.rstrip("/")
        self.checkpoint_sha256 = checkpoint_sha256
        self.session = requests.Session()
        self.session.trust_env = False

    def observe(self, rgb, frame_id, captured_s):
        rgb = np.ascontiguousarray(rgb)
        digest = hashlib.sha256(rgb.tobytes()).hexdigest()
        content = io.BytesIO()
        Image.fromarray(rgb).save(content, format="JPEG", quality=85, subsampling=0)
        image_bytes = content.getvalue()
        transmitted = np.asarray(Image.open(io.BytesIO(image_bytes)).convert("RGB"))
        sent_digest = hashlib.sha256(transmitted.tobytes()).hexdigest()
        started = time.monotonic()
        response = self.session.post(
            self.endpoint + "/observe",
            data=image_bytes,
            headers={
                "X-Pixel-SHA256": sent_digest,
                "X-Frame-ID": frame_id,
                "Content-Type": "image/jpeg",
            },
            timeout=(5, 30),
        )
        response.raise_for_status()
        result = response.json()
        if (
            result["pixel_sha256"] != sent_digest
            or result["frame_id"] != frame_id
            or result["checkpoint_sha256"] != self.checkpoint_sha256
        ):
            raise ValueError("Locator response frame/model binding mismatch")
        result.update(
            captured_s=captured_s,
            ready_s=time.monotonic(),
            rpc_s=time.monotonic() - started,
            original_pixel_sha256=digest,
            image_bytes=len(image_bytes),
        )
        return result
