import argparse
import base64
import json
import time
from pathlib import Path

import httpx
import numpy as np
from dataset import load_dataset, pixel_hash, write_json, write_jsonl
from PIL import Image

MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"


def build_prompt(data):
    return (
        f"Locate {data['target_id']}: {data['query']}. "
        "Return ONLY one JSON object with exactly target_id, visibility "
        "(visible|occluded|absent|unknown), bbox_xyxy_norm and anchor_xy_norm. "
        "Box is [x0,y0,x1,y1], edges divided by image width/height. "
        "Anchor is [x,y] on a visible target pixel, col/(width-1), row/(height-1). "
        "Coordinates must be within [0,1]. If not visible, both geometry fields must be null. "
        "If unsure, return unknown with null geometry. No 3D, state, actions or extra fields."
    )


def build_request(root, sample, model=MODEL, temperature=0):
    data = sample["input"]
    path = (root / data["image"]).resolve()
    if not path.is_relative_to((root / "inputs").resolve()):
        raise ValueError("Model images must come from inputs/, never labels/")
    with Image.open(path) as image:
        rgb = np.asarray(image.convert("RGB"))
    if pixel_hash(rgb) != data["pixel_sha256"]:
        raise ValueError("Input image hash mismatch")
    return dict(
        model=model,
        temperature=temperature,
        max_tokens=192,
        chat_template_kwargs={"enable_thinking": False},
        messages=[
            dict(
                role="user",
                content=[
                    dict(type="text", text=build_prompt(data)),
                    dict(
                        type="image_url",
                        image_url=dict(
                            url="data:image/png;base64,"
                            + base64.b64encode(path.read_bytes()).decode()
                        ),
                    ),
                ],
            )
        ],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--base-url", default="http://127.0.0.1:18829/v1")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--temperature", type=float, default=0)
    parser.add_argument("--timeout-s", type=float, default=90)
    parser.add_argument("--sample-id", action="append")
    args = parser.parse_args()
    root, samples = load_dataset(args.manifest)
    if args.sample_id:
        samples = [s for s in samples if s["sample_id"] in args.sample_id]
        if len(samples) != len(set(args.sample_id)):
            parser.error("Unknown sample-id filter")
    args.out.mkdir(parents=True, exist_ok=False)
    predictions, audited = [], []
    with httpx.Client(trust_env=False, timeout=args.timeout_s) as client:
        for sample in samples:
            request = build_request(root, sample, args.model, args.temperature)
            audited.append(
                dict(
                    sample_id=sample["sample_id"],
                    image=sample["input"]["image"],
                    prompt=request["messages"][0]["content"][0]["text"],
                    request_keys=sorted(request),
                    truth_fields_sent=[],
                )
            )
            if args.dry_run:
                continue
            result = dict(
                sample_id=sample["sample_id"],
                model=args.model,
                pixel_sha256=sample["input"]["pixel_sha256"],
                selection=None,
            )
            start = time.perf_counter()
            try:
                response = client.post(
                    args.base_url.rstrip("/") + "/chat/completions", json=request
                )
                result["http_status"] = response.status_code
                payload = response.json()
                result["response"] = payload
                response.raise_for_status()
                result["selection"] = payload["choices"][0]["message"]["content"]
                result["usage"] = payload.get("usage")
            except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
                result["error"] = f"{type(exc).__name__}: {exc}"
            result["latency_s"] = time.perf_counter() - start
            predictions.append(result)
            write_jsonl(args.out / "predictions.jsonl", predictions)
    write_jsonl(args.out / "requests_audit.jsonl", audited)
    write_json(
        args.out / "result.json",
        dict(
            dry_run=args.dry_run,
            samples=len(samples),
            requests_sent=len(predictions),
            annotation_read_by_request_builder=False,
        ),
    )
    print(
        json.dumps(dict(dry_run=args.dry_run, samples=len(samples), requests_sent=len(predictions)))
    )


if __name__ == "__main__":
    main()
