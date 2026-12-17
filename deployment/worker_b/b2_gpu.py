import argparse
import base64
import gzip
import io
import json
import os
import time
from pathlib import Path

import torch
from PIL import Image
from transformers import AutoProcessor, GenerationConfig, Qwen3_5ForConditionalGeneration

ROOT = Path("/home/wangxiaoyu/rua")
CODER = ROOT / "checkpoints/coder4b"
BASE = ROOT / "checkpoints/B2_qwen35_4b"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str))


def normalize(messages):
    import copy

    messages = copy.deepcopy(messages)
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            message["content"] = [dict(type="text", text=content)]
            continue
        for part in content:
            if part.get("type") == "image_url":
                url = part["image_url"]["url"]
                if not url.startswith("data:image/png;base64,"):
                    raise ValueError("Only immutable embedded PNG images accepted")
                rgb = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGB")
                part.clear()
                part.update(type="image", image=rgb)
    return messages


def encode(processor, body):
    batch = processor.apply_chat_template(
        normalize(body["messages"]),
        tools=body.get("tools"),
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
        enable_thinking=False,
    )
    batch.pop("mm_token_type_ids", None)
    return batch


def infer(model, processor, body):
    start = time.perf_counter()
    batch = encode(processor, body)
    count = batch["input_ids"].shape[-1]
    torch.cuda.reset_peak_memory_stats()
    result = dict(
        input_tokens=count,
        usage=None,
        processing_condition="text_before_image",
        temperature=0,
        output_budget=body.get("max_tokens", 192),
    )
    try:
        with torch.inference_mode():
            output = model.generate(
                **batch.to(model.device),
                do_sample=False,
                max_new_tokens=body.get("max_tokens", 192),
                max_time=90,
            )
        torch.cuda.synchronize()
        suffix = output[0, count:]
        result.update(
            selection=processor.decode(suffix, skip_special_tokens=True),
            usage=dict(
                prompt_tokens=count, completion_tokens=len(suffix), total_tokens=count + len(suffix)
            ),
            output_limit_hit=len(suffix) >= body.get("max_tokens", 192),
            peak_allocated_mib=torch.cuda.max_memory_allocated() / 1024**2,
            peak_reserved_mib=torch.cuda.max_memory_reserved() / 1024**2,
        )
    except torch.cuda.OutOfMemoryError as exc:
        result.update(
            error_category="oom",
            error=str(exc),
            peak_allocated_mib=torch.cuda.max_memory_allocated() / 1024**2,
        )
        torch.cuda.empty_cache()
    result["latency_s"] = time.perf_counter() - start
    return result


def layout(out):
    directory = out / "model_layout"
    directory.mkdir()
    for p in CODER.iterdir():
        if p.name not in {"model.safetensors", "model.safetensors.index.json"}:
            (directory / p.name).symlink_to(p)
    (directory / "model-main.safetensors").symlink_to(CODER / "model.safetensors")
    index = json.loads((CODER / "model.safetensors.index.json").read_text())
    index["weight_map"] = {
        k: "model-main.safetensors" if v == "model.safetensors" else v
        for k, v in index["weight_map"].items()
    }
    write(directory / "model.safetensors.index.json", index)
    return directory


def boundaries(model, processor, out):
    records = []
    for target in (2048, 3072, 4096, 6144, 8192, 10240):
        body = dict(
            messages=[dict(role="user", content="Say only OK. " + "data " * (target - 16))],
            max_tokens=8,
        )
        result = infer(model, processor, body)
        result["requested_input_approx"] = target
        write(out / f"boundary_{target}.json", result)
        records.append(result)
        print(json.dumps(dict(event="boundary", **result)), flush=True)
        if result.get("error_category") == "oom":
            break
    write(out / "boundaries.json", records)
    return records


def original(model, processor, out, max_safe):
    source = json.loads(
        gzip.decompress((ROOT / "worker_b2/historical_prompt.json.gz").read_bytes())
    )
    results = []
    for condition in ("original_text", "localization_text"):
        body = dict(
            messages=[
                dict(
                    role="user",
                    content=[dict(type="text", text=source[condition])]
                    + [
                        dict(type="image_url", image_url=dict(url=url))
                        for url in source["images"].values()
                    ],
                )
            ],
            tools=source["tools"],
            max_tokens=384,
        )
        count = encode(processor, body)["input_ids"].shape[-1]
        if count > max_safe:
            result = dict(
                status="skipped_unverified_length",
                input_tokens=count,
                max_safe=max_safe,
                usage=None,
            )
        else:
            result = infer(model, processor, body)
        result["condition"] = condition
        result["code_execution"] = False
        write(out / f"{condition}.json", result)
        results.append(result)
        print(json.dumps(dict(event="original_prompt", **result)), flush=True)
    return results


def compare(model, processor, out, name):
    bundle = json.loads(gzip.decompress((ROOT / "worker_b2/visual_bundle.json.gz").read_bytes()))
    jobs = [j for j in bundle["jobs"] if j["temperature"] == 0]
    for index, job in enumerate(jobs):
        body = job["body"]
        part = body["messages"][0]["content"][1]["image_url"]
        part["url"] = bundle["images"][part["url"]]
        result = infer(model, processor, body)
        result.update(
            sample_id=job["sample_id"], pixel_sha256=job["pixel_sha256"], model=name, temperature=0
        )
        with (out / "predictions.jsonl").open("a") as stream:
            stream.write(json.dumps(result) + "\n")
        print(
            json.dumps(
                dict(
                    event="comparison",
                    model=name,
                    done=index + 1,
                    latency_s=result["latency_s"],
                    error=result.get("error_category"),
                )
            ),
            flush=True,
        )
        if result.get("error_category") == "oom":
            break


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["coder", "base"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Expected one explicitly assigned idle GPU")
    torch.set_num_threads(4)
    checkpoint = layout(args.out) if args.mode == "coder" else BASE
    if args.mode == "base" and not any((ROOT / "logs").glob("B2_download_20261203*/complete.json")):
        raise RuntimeError("Base checkpoint lacks whole-file verification")
    processor = AutoProcessor.from_pretrained(
        CODER, local_files_only=True, min_pixels=65536, max_pixels=589824
    )
    start = time.perf_counter()
    model, info = Qwen3_5ForConditionalGeneration.from_pretrained(
        checkpoint,
        local_files_only=True,
        dtype=torch.bfloat16,
        device_map="cuda:0",
        attn_implementation="sdpa",
        output_loading_info=True,
    )
    model.eval()
    model.generation_config = GenerationConfig.from_pretrained(CODER, local_files_only=True)
    if any(
        info.get(k) for k in ["missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs"]
    ):
        raise RuntimeError(f"Nonempty model loading report: {info}")
    write(
        args.out / "load.json",
        dict(
            mode=args.mode,
            loading_info=info,
            load_s=time.perf_counter() - start,
            device=str(model.device),
            cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
            shared_processor=str(CODER),
            shared_generation_config=model.generation_config.to_dict(),
            checkpoint=str(checkpoint),
            backend="transformers-5.3.0 SDPA",
        ),
    )
    if args.mode == "coder":
        records = boundaries(model, processor, args.out)
        safe = max(r["input_tokens"] for r in records if not r.get("error_category"))
        original(model, processor, args.out, safe)
    compare(model, processor, args.out, args.mode)
    write(
        args.out / "complete.json",
        dict(mode=args.mode, status="complete", base_weights_modified=False),
    )


if __name__ == "__main__":
    main()
