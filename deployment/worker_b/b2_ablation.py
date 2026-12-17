import argparse
import base64
import copy
import gzip
import hashlib
import io
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from b2_gpu import BASE, CODER, ROOT, infer, layout, write
from PIL import Image
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["coder", "base"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    args = parser.parse_args()
    deadline = time.monotonic() + 1200
    while not (args.after / "complete.json").exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Preceding B2 job did not complete")
        time.sleep(5)
    import subprocess

    rows = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True
    )
    deadline = time.monotonic() + 60
    while int(rows.splitlines()[0]) >= 128:
        if time.monotonic() > deadline:
            raise RuntimeError("GPU not released after predecessor")
        time.sleep(2)
        rows = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True
        )
    args.out.mkdir(exist_ok=False)
    torch.set_num_threads(4)
    checkpoint = layout(args.out) if args.mode == "coder" else BASE
    processor = AutoProcessor.from_pretrained(
        CODER, local_files_only=True, min_pixels=65536, max_pixels=589824
    )
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        checkpoint,
        local_files_only=True,
        dtype=torch.bfloat16,
        device_map="cuda:0",
        attn_implementation="sdpa",
    ).eval()
    model.generation_config = GenerationConfig.from_pretrained(CODER, local_files_only=True)
    bundle = json.loads(gzip.decompress((ROOT / "worker_b2/visual_bundle.json.gz").read_bytes()))
    jobs = [job for job in bundle["jobs"] if job["temperature"] == 0][:8]
    records = []
    for side, order in [(256, "text_image"), (256, "image_text"), (1024, "image_text")]:
        for job in jobs:
            body = copy.deepcopy(job["body"])
            parts = body["messages"][0]["content"]
            url = bundle["images"][parts[1]["image_url"]["url"]]
            image = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGB")
            resized = image.resize((side, side), Image.Resampling.BICUBIC)
            buffer = io.BytesIO()
            resized.save(buffer, format="PNG")
            parts[1]["image_url"]["url"] = (
                "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
            )
            if order == "image_text":
                body["messages"][0]["content"] = parts[::-1]
            result = infer(model, processor, body)
            result.update(
                sample_id=job["sample_id"],
                pixel_sha256=job["pixel_sha256"],
                transmitted_pixel_sha256=hashlib.sha256(np.asarray(resized).tobytes()).hexdigest(),
                image_side=side,
                content_order=order,
                processing_condition=order,
                model=args.mode,
            )
            records.append(result)
            with (args.out / "predictions.jsonl").open("a") as stream:
                stream.write(json.dumps(result) + "\n")
            print(
                json.dumps(
                    dict(
                        event="ablation",
                        done=len(records),
                        side=side,
                        order=order,
                        latency_s=result["latency_s"],
                    )
                ),
                flush=True,
            )
    write(
        args.out / "complete.json",
        dict(
            requests=len(records),
            original_images_untouched=True,
            transformed_inputs_explicit=True,
            cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
        ),
    )


if __name__ == "__main__":
    main()
