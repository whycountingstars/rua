import argparse
import hashlib
import io
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--port", type=int, default=18847)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(Path(__file__).parent))
    from segmentation_locator import SegmentationLocator

    locator = SegmentationLocator(args.weights, args.sha, 0.05)
    locator.observe(np.zeros((640, 640, 3), np.uint8), "warmup", time.monotonic())
    mutex = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *values):
            pass

        def respond(self, status, payload):
            content = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if self.path != "/healthz":
                self.respond(404, dict(error="unknown_path"))
                return
            self.respond(
                200,
                dict(ready=True, checkpoint_sha256=args.sha, model="YOLO11s-seg", threshold=0.05),
            )

        def do_POST(self):
            if self.path != "/observe":
                self.respond(404, dict(error="unknown_path"))
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4_000_000:
                    raise ValueError("Invalid image size")
                content = self.rfile.read(length)
                image = np.asarray(Image.open(io.BytesIO(content)).convert("RGB"))
                if max(image.shape[:2]) > 1280 or min(image.shape[:2]) < 32:
                    raise ValueError("Invalid image dimensions")
                digest = hashlib.sha256(image.tobytes()).hexdigest()
                if digest != self.headers.get("X-Pixel-SHA256"):
                    raise ValueError("RGB digest mismatch")
                frame_id = self.headers["X-Frame-ID"]
                with mutex:
                    result = locator.observe(image, frame_id, time.monotonic())
                result.pop("captured_at_monotonic")
                result["clock_scope"] = (
                    "model_pipeline_s is remote-local; capture age owned by caller"
                )
                with (args.out / "requests.jsonl").open("a") as handle:
                    handle.write(json.dumps(result) + "\n")
                self.respond(200, result)
            except Exception as exc:
                self.respond(400, dict(error=f"{type(exc).__name__}: {exc}"))

    print("LOCATOR_READY", args.port, flush=True)
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
