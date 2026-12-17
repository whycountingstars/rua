import argparse
import hashlib
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from fastvision_head import SpatialQueryHead, decode, training_loss
from PIL import Image
from safetensors import safe_open
from transformers import AutoConfig, AutoProcessor
from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5VisionModel

CHECKPOINT = Path("/home/wangxiaoyu/rua/checkpoints/coder4b")


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def load_frozen():
    config = AutoConfig.from_pretrained(CHECKPOINT, local_files_only=True)
    model = Qwen3_5VisionModel(config.vision_config).to(torch.bfloat16)
    state = {}
    embedding = None
    manifest = json.loads((CHECKPOINT / "model.safetensors.index.json").read_text())["weight_map"]
    for filename in sorted(set(manifest.values())):
        with safe_open(CHECKPOINT / filename, framework="pt", device="cpu") as handle:
            for key in handle.keys():
                if ".visual." in key:
                    state[key.split(".visual.", 1)[1]] = handle.get_tensor(key)
                elif key.endswith("embed_tokens.weight"):
                    embedding = handle.get_tensor(key)
    model.load_state_dict(state, strict=True)
    if embedding is None:
        raise ValueError("Missing frozen text embedding")
    model.requires_grad_(False).eval().to("cuda")
    return model, embedding


def encode(vision, processor, image_path):
    image = Image.open(image_path).convert("RGB")
    batch = processor.image_processor(images=[image], return_tensors="pt")
    grid = batch["image_grid_thw"].to("cuda")
    pixels = batch["pixel_values"].to("cuda", dtype=torch.bfloat16)
    with torch.inference_mode():
        output = vision(pixels, grid_thw=grid).pooler_output
    height, width = int(grid[0, 1]) // 2, int(grid[0, 2]) // 2
    if output.shape[0] != height * width:
        raise ValueError("Merged vision grid differs from output")
    return output, height, width


def score(prediction, row, data):
    mask = np.load(data / row["mask"], allow_pickle=False)["mask"].astype(bool)
    visible = bool(mask.any())
    output_visible = prediction["visibility"] == "visible"
    hit = False
    if visible and output_visible:
        x, y = prediction["anchor_xy_norm"]
        hit = bool(mask[round(y * (mask.shape[0] - 1)), round(x * (mask.shape[1] - 1))])
    correct = hit if visible else prediction["visibility"] == row["answer"]["visibility"]
    return dict(
        truth_visibility=row["answer"]["visibility"],
        anchor_on_target=hit,
        truth_visible=visible,
        output_visible=output_visible,
        semantic_correct=correct,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads((args.data / "plan.json").read_text())
    torch.manual_seed(plan["seed"])
    np.random.seed(plan["seed"])
    random.seed(plan["seed"])
    torch.set_num_threads(4)
    records = {
        s: [json.loads(r) for r in (args.data / (s + ".jsonl")).read_text().splitlines()]
        for s in ("train", "validation", "test")
    }
    start = time.perf_counter()
    report = dict(
        status="starting",
        deployment_ready=False,
        full_language_model_loaded=False,
        cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
        plan=plan,
    )
    try:
        if not torch.cuda.is_available():
            raise RuntimeError("No CUDA, no CPU fallback")
        vision, embeddings = load_frozen()
        processor = AutoProcessor.from_pretrained(
            CHECKPOINT,
            local_files_only=True,
            min_pixels=plan["image_min_pixels"],
            max_pixels=plan["image_max_pixels"],
        )
        head = SpatialQueryHead(width=plan["feature_width"]).cuda()
        report.update(
            visual_parameters=sum(p.numel() for p in vision.parameters()),
            head_parameters=sum(p.numel() for p in head.parameters()),
        )
        cache = {}
        queries = {}
        timings = []
        for row in [r for rows in records.values() for r in rows]:
            if row["query"] not in queries:
                ids = processor.tokenizer.encode(row["query"], add_special_tokens=False)
                queries[row["query"]] = embeddings[ids].float().mean(0).cuda()
            key = row["pixel_sha256"]
            if key in cache:
                continue
            image_path = args.data / row["image"]
            with Image.open(image_path) as image:
                if hashlib.sha256(np.asarray(image.convert("RGB")).tobytes()).hexdigest() != key:
                    raise ValueError("RGB content changed")
            torch.cuda.synchronize()
            t = time.perf_counter()
            features, height, width = encode(vision, processor, image_path)
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - t
            cache[key] = (features.detach().clone(), height, width)
            timings.append(dict(pixel_sha256=key, visual_pipeline_s=elapsed, grid=[height, width]))
            if len(cache) % 10 == 0:
                print(json.dumps(dict(event="feature", images=len(cache))), flush=True)
        write(args.out / "feature_timings.json", timings)
        optimizer = torch.optim.AdamW(
            head.parameters(), lr=plan["learning_rate"], weight_decay=0.01
        )
        training = []
        for epoch in range(plan["epochs"]):
            head.train()
            order = list(records["train"])
            random.Random(plan["seed"] + epoch).shuffle(order)
            losses = []
            for row in order:
                features, height, width = cache[row["pixel_sha256"]]
                value = training_loss(
                    head, features, queries[row["query"]], row["answer"], height, width
                )
                if not torch.isfinite(value):
                    raise RuntimeError("Nonfinite head loss")
                optimizer.zero_grad(set_to_none=True)
                value.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
                optimizer.step()
                losses.append(float(value.detach()))
            training.append(dict(epoch=epoch + 1, train_loss=float(np.mean(losses))))
            if epoch % 5 == 0:
                print(json.dumps(dict(event="train", **training[-1])), flush=True)
        write(args.out / "training.json", training)
        torch.save(
            {k: v.detach().cpu().clone() for k, v in head.state_dict().items()},
            args.out / "head_final.pt",
        )
        head.eval()
        details = []
        with torch.inference_mode():
            for split in ("train", "validation", "test"):
                for row in records[split]:
                    features, height, width = cache[row["pixel_sha256"]]
                    torch.cuda.synchronize()
                    t = time.perf_counter()
                    answer = decode(
                        head, features, queries[row["query"]], height, width, row["target_id"]
                    )
                    torch.cuda.synchronize()
                    elapsed = time.perf_counter() - t
                    details.append(
                        dict(
                            sample_id=row["sample_id"],
                            split=split,
                            pixel_sha256=row["pixel_sha256"],
                            answer=answer,
                            head_only_s=elapsed,
                            **score(answer, row, args.data),
                        )
                    )
        with (args.out / "predictions.jsonl").open("w") as handle:
            for row in details:
                handle.write(json.dumps(row) + "\n")
        benchmark = []
        with torch.inference_mode():
            for row in records["validation"][:12]:
                for repeat in range(3):
                    torch.cuda.synchronize()
                    t = time.perf_counter()
                    features, height, width = encode(vision, processor, args.data / row["image"])
                    decode(head, features, queries[row["query"]], height, width, row["target_id"])
                    torch.cuda.synchronize()
                    benchmark.append(
                        dict(
                            sample_id=row["sample_id"],
                            repeat=repeat,
                            visual_plus_head_s=time.perf_counter() - t,
                        )
                    )
        write(args.out / "latency.json", benchmark)
        scores = {}
        for split in ("train", "validation", "test"):
            rows = [r for r in details if r["split"] == split]
            visible = [r for r in rows if r["truth_visible"]]
            scored = [r for r in visible if r["output_visible"]]
            scores[split] = dict(
                samples=len(rows),
                visible=len(visible),
                hits=sum(r["anchor_on_target"] for r in visible),
                visible_hit_rate=sum(r["anchor_on_target"] for r in visible) / len(visible),
                visible_output_coverage=len(scored) / len(visible),
                selective_visible_accuracy=sum(r["anchor_on_target"] for r in scored) / len(scored)
                if scored
                else None,
                semantic_correct=sum(r["semantic_correct"] for r in rows),
                output_counts=dict(Counter(r["answer"]["visibility"] for r in rows)),
            )
        report.update(
            status="completed",
            scores=scores,
            latency_s=dict(
                p50=float(np.percentile([r["visual_plus_head_s"] for r in benchmark], 50)),
                p95=float(np.percentile([r["visual_plus_head_s"] for r in benchmark], 95)),
            ),
            peak_allocated_mib=torch.cuda.max_memory_allocated() / 2**20,
            artifact_sha256=hashlib.sha256((args.out / "head_final.pt").read_bytes()).hexdigest(),
            limitations=plan["limitations"]
            + [
                "Model-local latency excludes SSH/network/camera/control",
                "Target mean token embedding is not a full language interpretation",
                "No temporal state/holding/completion learned or tested",
            ],
        )
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        report["wall_s"] = time.perf_counter() - start
        write(args.out / "result.json", report)
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
