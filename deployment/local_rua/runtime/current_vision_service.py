import argparse
import base64
import hashlib
import io
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/training"))
from part_point_refiner import PointRefiner, base  # noqa: E402

sys.path.insert(0, str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_deps"))
os.environ["YOLO_CONFIG_DIR"] = str(ROOT / "runs/A_part_point_refiner_20261209_v1/yolo_config")
import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from torchvision.ops import nms  # noqa: E402

from ultralytics import YOLO  # noqa: E402


class CurrentVision:
    def __init__(self):
        torch.set_num_threads(3)
        self.detector_path = ROOT / "runs/A_parent_candidates_20261209_v1/yolo11m.pt"
        self.head_path = ROOT / "runs/A_part_point_refiner_clean_20261209_v1/best.pt"
        self.metadata = {
            "detector_sha256": hashlib.sha256(self.detector_path.read_bytes()).hexdigest(),
            "head_sha256": hashlib.sha256(self.head_path.read_bytes()).hexdigest(),
            "model": "YOLO11m-960-FP16+clean256-point-refiner",
            "reliability_gate_passed": False,
        }
        checkpoint = torch.load(self.head_path, map_location="cpu", weights_only=True)
        self.head = PointRefiner().cuda().eval()
        self.head.load_state_dict(checkpoint["model"])
        self.threshold = checkpoint["metrics"]["threshold"]
        self.detector = YOLO(str(self.detector_path))
        self.predict(np.zeros((640, 640, 3), np.uint8))
        base.predict_crops(
            self.head,
            np.zeros((256, 256, 3), np.uint8),
            [
                dict(
                    category=base.CLASSES[0], parent_bbox_xyxy=[0, 0, 256, 256], parent_confidence=1
                )
            ],
            self.threshold,
        )

    @torch.inference_mode()
    def predict(self, rgb):
        torch.cuda.synchronize()
        started = time.perf_counter()
        found = self.detector.predict(
            rgb[:, :, ::-1].copy(),
            imgsz=960,
            half=True,
            device=0,
            conf=0.1,
            classes=[39, 41, 63],
            verbose=False,
        )[0]
        names = {"cup": "mug", "bottle": "bottle", "laptop": "laptop_computer"}
        parents = [
            dict(
                category=names[found.names[int(b.cls[0])]],
                confidence=float(b.conf[0]),
                bbox_xyxy=b.xyxy[0].tolist(),
            )
            for b in found.boxes
        ]
        crops = []
        for part in base.CLASSES:
            group = [p for p in parents if p["category"] == part.split(":")[0]]
            if not group:
                continue
            keep = nms(
                torch.tensor([p["bbox_xyxy"] for p in group]),
                torch.tensor([p["confidence"] for p in group]),
                0.5,
            )[:10]
            for index in keep:
                p = group[int(index)]
                crops.append(
                    dict(
                        category=part,
                        parent_bbox_xyxy=p["bbox_xyxy"],
                        parent_confidence=p["confidence"],
                    )
                )
        parts = base.predict_crops(self.head, rgb, crops, self.threshold)
        torch.cuda.synchronize()
        latency = time.perf_counter() - started
        return dict(
            **self.metadata,
            parents=parents,
            parts=parts,
            model_pipeline_s=latency,
            pixel_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18771)
    args = parser.parse_args()
    vision = CurrentVision()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.reply({"ready": True, **vision.metadata})

        def reply(self, value, status=200):
            payload = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            try:
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                rgb = np.asarray(
                    Image.open(io.BytesIO(base64.b64decode(data["png"]))).convert("RGB")
                )
                self.reply(vision.predict(rgb))
            except Exception as exc:
                self.reply({"error": f"{type(exc).__name__}: {exc}"}, 500)

        def log_message(self, *_):
            pass

    print(json.dumps({"ready": True, "port": args.port, **vision.metadata}), flush=True)
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
