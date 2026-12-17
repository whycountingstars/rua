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
from transformers.generation.streamers import BaseStreamer

ROOT = Path("/home/wangxiaoyu/rua")
CHECKPOINT = ROOT / "checkpoints/coder4b"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, default=str))


class TokenClock(BaseStreamer):
    def __init__(self):
        self.prompt = True
        self.times = []
        self.ids = []

    def put(self, value):
        if self.prompt:
            self.prompt = False
            return
        torch.cuda.synchronize()
        self.times.append(time.perf_counter())
        self.ids.extend(value.reshape(-1).tolist())

    def end(self):
        pass


def encode(processor, body):
    messages = []
    for message in body["messages"]:
        blocks = []
        for part in message["content"]:
            if part["type"] == "text":
                blocks.append(part)
            else:
                raw = base64.b64decode(part["image_url"]["url"].split(",", 1)[1])
                blocks.append(dict(type="image", image=Image.open(io.BytesIO(raw)).convert("RGB")))
        messages.append(dict(role=message["role"], content=blocks))
    batch = processor.apply_chat_template(
        messages,
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
        enable_thinking=False,
    )
    batch.pop("mm_token_type_ids", None)
    return batch


def measure(model, processor, body, instrument=True):
    started = time.perf_counter()
    batch = encode(processor, body)
    prepared = time.perf_counter()
    batch = batch.to(model.device)
    torch.cuda.synchronize()
    transferred = time.perf_counter()
    prompt_tokens = batch["input_ids"].shape[-1]
    clock = TokenClock() if instrument else None
    torch.cuda.reset_peak_memory_stats()
    options = dict(do_sample=False, max_new_tokens=body.get("max_tokens", 192), max_time=90)
    if clock is not None:
        options["streamer"] = clock
    with torch.inference_mode():
        output = model.generate(**batch, **options)
    torch.cuda.synchronize()
    generated = time.perf_counter()
    suffix = output[0, prompt_tokens:]
    raw = processor.decode(suffix, skip_special_tokens=True)
    finished = time.perf_counter()
    times = clock.times if clock else []
    result = dict(
        raw=raw,
        selection=raw,
        usage=dict(
            prompt_tokens=prompt_tokens,
            completion_tokens=len(suffix),
            total_tokens=prompt_tokens + len(suffix),
        ),
        latency_s=finished - started,
        preprocess_s=prepared - started,
        transfer_s=transferred - prepared,
        generate_s=generated - transferred,
        text_decode_s=finished - generated,
        first_token_s=None if not times else times[0] - transferred,
        request_to_first_token_s=None if not times else times[0] - started,
        decode_after_first_s=None if not times else generated - times[0],
        inter_token_gaps_s=[right - left for left, right in zip(times, times[1:], strict=False)],
        generated_ids=suffix.tolist(),
        streamed_ids=[] if clock is None else clock.ids,
        output_limit_hit=len(suffix) >= body.get("max_tokens", 192),
        instrumented=instrument,
        peak_allocated_mib=torch.cuda.max_memory_allocated() / 1024**2,
        peak_reserved_mib=torch.cuda.max_memory_reserved() / 1024**2,
        timing_scope="Node-local synchronized instrumented wall time; not planner/robot end-to-end",
    )
    if clock is not None and clock.ids != suffix.tolist():
        raise ValueError("Streamer tokens do not match model generated suffix")
    return result


def model_layout(out):
    folder = out / "layout"
    folder.mkdir()
    for path in CHECKPOINT.iterdir():
        if path.name not in {"model.safetensors", "model.safetensors.index.json"}:
            (folder / path.name).symlink_to(path)
    (folder / "main.safetensors").symlink_to(CHECKPOINT / "model.safetensors")
    index = json.loads((CHECKPOINT / "model.safetensors.index.json").read_text())
    index["weight_map"] = {
        k: "main.safetensors" if v == "model.safetensors" else v
        for k, v in index["weight_map"].items()
    }
    write(folder / "model.safetensors.index.json", index)
    return folder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--payload", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Exactly one explicitly assigned GPU required")
    torch.set_num_threads(4)
    bundle = json.loads(gzip.decompress(args.payload.read_bytes()))
    processor = AutoProcessor.from_pretrained(
        CHECKPOINT, local_files_only=True, min_pixels=65536, max_pixels=589824
    )
    start = time.perf_counter()
    model, info = Qwen3_5ForConditionalGeneration.from_pretrained(
        model_layout(args.out),
        local_files_only=True,
        dtype=torch.bfloat16,
        device_map="cuda:0",
        attn_implementation="sdpa",
        output_loading_info=True,
    )
    if any(
        info.get(k) for k in ["missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs"]
    ):
        raise ValueError(str(info))
    model.eval()
    model.generation_config = GenerationConfig.from_pretrained(CHECKPOINT, local_files_only=True)
    write(
        args.out / "load.json",
        dict(
            load_s=time.perf_counter() - start,
            cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
            loading_info=info,
        ),
    )
    overhead = []
    text_body = dict(
        messages=[
            dict(
                role="user",
                content=[
                    dict(
                        type="text", text="Count from 1 to 12, separated by commas. No explanation."
                    )
                ],
            )
        ],
        max_tokens=64,
    )
    for index, instrument in enumerate([False, True, True, False, False, True]):
        result = measure(model, processor, text_body, instrument)
        result["index"] = index
        overhead.append(result)
        write(args.out / f"instrumentation_{index}.json", result)
    write(args.out / "instrumentation.json", overhead)
    for index, job in enumerate(bundle["jobs"]):
        body = job["body"]
        part = body["messages"][0]["content"][1]["image_url"]
        part["url"] = bundle["images"][part["url"]]
        result = dict(
            sample_id=job["sample_id"],
            pixel_sha256=job["pixel_sha256"],
            condition=job["condition"],
            usage=None,
        )
        try:
            result.update(measure(model, processor, body))
        except Exception as exc:
            result.update(
                error=f"{type(exc).__name__}: {exc}",
                error_category="oom" if isinstance(exc, torch.cuda.OutOfMemoryError) else "runtime",
            )
        with (args.out / "predictions.jsonl").open("a") as stream:
            stream.write(json.dumps(result) + "\n")
        print(
            json.dumps(
                dict(
                    index=index,
                    sample_id=job["sample_id"],
                    condition=job["condition"],
                    latency_s=result.get("latency_s"),
                    ttft=result.get("first_token_s"),
                    error=result.get("error"),
                )
            ),
            flush=True,
        )
        if result.get("error"):
            break
    write(
        args.out / "complete.json",
        dict(
            requests=index + 1,
            expected=len(bundle["jobs"]),
            all_requests_complete=index + 1 == len(bundle["jobs"]),
            actions=0,
            training=False,
        ),
    )


if __name__ == "__main__":
    main()
