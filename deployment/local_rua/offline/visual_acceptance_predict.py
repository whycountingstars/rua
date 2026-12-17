import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/local_rua/runtime"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    args = parser.parse_args()
    os.environ["CUDA_VISIBLE_DEVICES"] = args.device_uuid
    from current_vision_service import CurrentVision, base, nms, np, torch
    from PIL import Image

    args.out.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    model = CurrentVision()
    load_s = time.perf_counter() - started
    expected = {
        "detector_sha256": "d5ffc1a674953a08e11a8d21e022781b1b23a19b730afc309290bd9fb5305b95",
        "head_sha256": "f31bd2b62987e26d2d5d9002e888da15d7ed56114020ce1c52f1cd5bb81b8e8b",
    }
    assert all(model.metadata[key] == value for key, value in expected.items())
    manifests = sorted(args.data.glob("*/inputs.jsonl"))
    metadata = dict(
        **model.metadata,
        device_uuid=args.device_uuid,
        visible_device_name=torch.cuda.get_device_name(0),
        load_and_warmup_s=load_s,
        inputs_only=True,
        input_manifests={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in manifests},
        warmup_calls_excluded_from_frame_latency=True,
        token_usage_applicable=False,
        part_threshold=model.threshold,
    )
    (args.out / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (args.out / "predictor_source.py").write_bytes(Path(__file__).read_bytes())
    count = 0
    with (args.out / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for manifest in manifests:
            for line in manifest.read_bytes().splitlines():
                row = json.loads(line)
                rgb = np.array(Image.open(manifest.parent / row["image"]).convert("RGB"))
                assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
                torch.cuda.synchronize()
                started = time.perf_counter()
                with torch.inference_mode():
                    found = model.detector.predict(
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
                            category=names[found.names[int(box.cls[0])]],
                            confidence=float(box.conf[0]),
                            bbox_xyxy=box.xyxy[0].tolist(),
                        )
                        for box in found.boxes
                    ]
                    torch.cuda.synchronize()
                    detector_end = time.perf_counter()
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
                            parent = group[int(index)]
                            crops.append(
                                dict(
                                    category=part,
                                    parent_bbox_xyxy=parent["bbox_xyxy"],
                                    parent_confidence=parent["confidence"],
                                )
                            )
                    parts = base.predict_crops(model.head, rgb, crops, model.threshold)
                    torch.cuda.synchronize()
                    ended = time.perf_counter()
                prediction = dict(
                    sample_id=row["sample_id"],
                    pixel_sha256=row["pixel_sha256"],
                    step=row["step"],
                    parents=parents,
                    parts=parts,
                    detector_s=detector_end - started,
                    part_increment_s=ended - detector_end,
                    total_s=ended - started,
                    token_usage_applicable=False,
                )
                handle.write(json.dumps(prediction) + "\n")
                handle.flush()
                count += 1
    print(json.dumps(dict(frames=count, load_and_warmup_s=load_s)), flush=True)


if __name__ == "__main__":
    main()
