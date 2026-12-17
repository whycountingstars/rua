"""Bounded, serial Transformers adapter for the pinned multimodal 4B checkpoint.

Compatibility baseline on Turing, not a throughput-equivalent SGLang reproduction.
Only loopback and data-URI images are accepted. Tools are parsed, never executed here.
"""

import argparse
import base64
import copy
import io
import json
import os
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from protocol import parse_reply

MODEL_ID = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"
ROOT = Path("/home/wangxiaoyu/rua")
LOCK = threading.Lock()


def normalize(messages):
    from PIL import Image

    messages = copy.deepcopy(messages)
    for msg in messages:
        if msg.get("content") is None:
            msg["content"] = ""
        if isinstance(msg["content"], str):
            msg["content"] = [{"type": "text", "text": msg["content"]}]
        if isinstance(msg["content"], list):
            for part in msg["content"]:
                if part.get("type") == "image_url":
                    url = part["image_url"]["url"]
                    if not url.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
                        raise ValueError("Only local data-URI PNG/JPEG images supported")
                    image = Image.open(
                        io.BytesIO(base64.b64decode(url.split(",", 1)[1], validate=True))
                    ).convert("RGB")
                    part.clear()
                    part.update(type="image", image=image)
                elif part.get("type") != "text":
                    raise ValueError("Unsupported content block")
        for call in msg.get("tool_calls", []):
            if isinstance(call["function"].get("arguments"), str):
                call["function"]["arguments"] = json.loads(call["function"]["arguments"])
    return messages


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18829)
    parser.add_argument("--context", type=int, default=32768)
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    parser.add_argument("--image-max-pixels", type=int, default=768 * 768)
    parser.add_argument("--max-time-s", type=float, default=180)
    parser.add_argument("--dtype", choices=["bfloat16", "float16"], default="bfloat16")
    parser.add_argument("--weight-memory-gib", type=int, default=8)
    parser.add_argument("--max-input-tokens", type=int, default=4096)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    run_dir = args.run_dir or ROOT / "logs"
    run_dir.mkdir(parents=True, exist_ok=True)
    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

    torch.set_num_threads(4)
    start = time.perf_counter()
    checkpoint = ROOT / "checkpoints/coder4b"
    if not (ROOT / "logs/coder_download_complete.json").exists():
        raise RuntimeError("Checkpoint has not passed full-file verification")
    # The upstream repo has both model.safetensors and an index with an extra MTP
    # shard. Force indexed loading without modifying the verified original files.
    layout = (
        run_dir / "coder4b_transformers"
        if args.run_dir
        else ROOT / "checkpoints/coder4b_transformers"
    )
    layout.mkdir(exist_ok=True)
    index = json.loads((checkpoint / "model.safetensors.index.json").read_text())
    for path in checkpoint.iterdir():
        if path.name in {"model.safetensors", "model.safetensors.index.json"}:
            continue
        link = layout / path.name
        if not link.exists():
            link.symlink_to(path)
    main_link = layout / "model-main-00001.safetensors"
    if not main_link.exists():
        main_link.symlink_to(checkpoint / "model.safetensors")
    index["weight_map"] = {
        k: ("model-main-00001.safetensors" if v == "model.safetensors" else v)
        for k, v in index["weight_map"].items()
    }
    (layout / "model.safetensors.index.json").write_text(json.dumps(index))
    processor = AutoProcessor.from_pretrained(
        checkpoint, local_files_only=True, min_pixels=256 * 256, max_pixels=args.image_max_pixels
    )
    model, loading_info = Qwen3_5ForConditionalGeneration.from_pretrained(
        layout,
        local_files_only=True,
        dtype=getattr(torch, args.dtype),
        device_map="auto",
        max_memory={i: f"{args.weight_memory_gib}GiB" for i in range(torch.cuda.device_count())},
        attn_implementation="sdpa",
        output_loading_info=True,
    )
    model.eval()
    missing = [k for k in loading_info.get("missing_keys", []) if k != "lm_head.weight"]
    unexpected = [k for k in loading_info.get("unexpected_keys", []) if not k.startswith("mtp.")]
    if (
        missing
        or unexpected
        or loading_info.get("mismatched_keys")
        or loading_info.get("error_msgs")
    ):
        raise RuntimeError(f"Unverified checkpoint key loading: {loading_info}")
    load_report = dict(
        model=MODEL_ID,
        backend="transformers-5.3.0",
        dtype=args.dtype,
        cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
        device_map={
            k: str(v) for k, v in getattr(model, "hf_device_map", {"": model.device}).items()
        },
        load_s=time.perf_counter() - start,
        options={k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        loading_info=json.loads(
            json.dumps(
                loading_info,
                default=lambda value: sorted(value) if isinstance(value, set) else str(value),
            )
        ),
    )
    (run_dir / "coder_load.json").write_text(json.dumps(load_report, indent=2, default=str))
    print("CODER_LOADED", json.dumps(load_report), flush=True)

    def infer(body):
        request_start = time.perf_counter()
        if body.get("model") != MODEL_ID or body.get("stream"):
            raise ValueError("Only the pinned model and non-streaming requests supported")
        requested = int(body.get("max_tokens", 512))
        if not 1 <= requested <= args.max_new_tokens:
            raise ValueError(
                f"max_tokens must be 1..{args.max_new_tokens}; request was {requested}"
            )
        messages = normalize(body["messages"])
        tools = body.get("tools") or []
        inputs = processor.apply_chat_template(
            messages,
            tools=tools or None,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
            enable_thinking=body.get("chat_template_kwargs", {}).get("enable_thinking", True),
        )
        # The repository's Qwen3VL processor emits this optional training hint;
        # Qwen3.5 generation derives multimodal positions from image_grid_thw.
        inputs.pop("mm_token_type_ids", None)
        tokens = inputs["input_ids"].shape[-1]
        if tokens > args.max_input_tokens:
            raise ValueError(
                f"Input {tokens} exceeds configured compatibility limit "
                f"{args.max_input_tokens}; optimized prefill is required"
            )
        if tokens + requested > args.context:
            raise ValueError(f"Context budget exceeded: {tokens}+{requested}>{args.context}")
        inputs = inputs.to(model.device)
        temperature = float(body.get("temperature", 1.0))
        options = dict(
            max_new_tokens=requested,
            do_sample=temperature > 0,
            max_time=min(args.max_time_s, float(body.get("max_time_s", args.max_time_s))),
        )
        if temperature > 0:
            options.update(
                temperature=temperature,
                top_p=float(body.get("top_p", 0.95)),
                top_k=int(body.get("top_k", 20)),
            )
        start = time.perf_counter()
        for device in range(torch.cuda.device_count()):
            torch.cuda.reset_peak_memory_stats(device)
        with torch.inference_mode():
            output = model.generate(**inputs, **options)
        torch.cuda.synchronize()
        generated = output[0, tokens:]
        raw = processor.decode(generated, skip_special_tokens=True)
        ended = int(generated[-1]) in (
            model.generation_config.eos_token_id
            if isinstance(model.generation_config.eos_token_id, list)
            else [model.generation_config.eos_token_id]
        )
        parse_error = None
        try:
            message, reason = parse_reply(raw, tools, truncated=not ended)
        except (ValueError, TypeError, KeyError) as exc:
            parse_error = str(exc)
            message, reason = {"role": "assistant", "content": raw}, "stop"
        except Exception as exc:
            # JSON-schema failures also must not turn into executable calls.
            parse_error = f"{type(exc).__name__}: {str(exc)[:300]}"
            message, reason = {"role": "assistant", "content": raw}, "stop"
        missing = body.get("tool_choice") == "required" and not message.get("tool_calls")
        response = dict(
            id="chatcmpl_" + uuid.uuid4().hex,
            object="chat.completion",
            created=int(time.time()),
            model=MODEL_ID,
            choices=[dict(index=0, message=message, finish_reason=reason)],
            usage=dict(
                prompt_tokens=tokens,
                completion_tokens=len(generated),
                total_tokens=tokens + len(generated),
                prompt_tokens_details={"cached_tokens": 0},
            ),
            diagnostics=dict(
                inference_s=time.perf_counter() - start,
                preprocessing_s=start - request_start,
                peak_allocated_mib=[
                    torch.cuda.max_memory_allocated(i) / 1024**2
                    for i in range(torch.cuda.device_count())
                ],
                peak_reserved_mib=[
                    torch.cuda.max_memory_reserved(i) / 1024**2
                    for i in range(torch.cuda.device_count())
                ],
                parse_error=parse_error,
                required_tool_missing=missing,
                ended=ended,
            ),
        )
        # Inputs contain images; log only settings, generated text and token measurements.
        record = {
            "id": response["id"],
            "time": time.time(),
            "usage": response["usage"],
            "diagnostics": response["diagnostics"],
            "temperature": temperature,
            "raw": raw,
            "tools": [t["function"]["name"] for t in tools],
        }
        with (run_dir / "coder_requests.jsonl").open("a") as log:
            log.write(json.dumps(record, ensure_ascii=False) + "\n")
        del inputs, output, generated
        return response

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, payload):
            content = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            if self.path == "/health":
                self.reply(200, {"ready": True, **load_report})
            elif self.path == "/v1/models":
                self.reply(200, {"object": "list", "data": [{"id": MODEL_ID, "object": "model"}]})
            else:
                self.reply(404, {"error": "unknown path"})

        def do_POST(self):
            if self.path != "/v1/chat/completions":
                return self.reply(404, {"error": "unknown path"})
            if not LOCK.acquire(blocking=False):
                return self.reply(409, {"error": "single-request inference is busy"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 24 * 1024 * 1024:
                    raise ValueError("Request body must be 1..24 MiB")
                body = json.loads(self.rfile.read(size))
                self.reply(200, infer(body))
            except (ValueError, KeyError, TypeError) as exc:
                traceback.print_exc()
                self.reply(400, {"error": str(exc)[:1000]})
            except Exception as exc:
                traceback.print_exc()
                torch.cuda.empty_cache()
                self.reply(500, {"error": f"{type(exc).__name__}: {str(exc)[:1000]}"})
            finally:
                LOCK.release()

    print("CODER_SERVICE_READY", args.port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
