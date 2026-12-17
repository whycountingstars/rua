import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

WEIGHT_SHA = "9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2"
WEIGHT_BYTES = 10350019328


def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            value.update(block)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--request", type=Path)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    report = dict(
        scope="official_FastRUA4B_weight_real_generation_probe_not_robot_episode",
        model_id="Haodong082399/Fast-RUA-4B-SFT",
        revision="80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101",
        exact_weight_sha_verified=False,
        model_loaded=False,
        generated=False,
        python=sys.version,
        device_uuid=args.device_uuid,
        backend="Transformers_eager_not_paper_DFlash_latency_reproduction",
    )

    def save():
        (args.out / "receipt.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    save()
    weight = args.checkpoint / "model.safetensors"
    if weight.stat().st_size != WEIGHT_BYTES or sha(weight) != WEIGHT_SHA:
        raise ValueError("exact_official_weight_size_and_SHA_required")
    report["exact_weight_sha_verified"] = True
    report["weight_verification_seconds"] = time.perf_counter() - started
    os.environ["CUDA_VISIBLE_DEVICES"] = args.device_uuid
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    try:
        import torch
        import transformers
        from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

        report.update(torch=torch.__version__, transformers=transformers.__version__)
        save()
        processor = AutoProcessor.from_pretrained(args.checkpoint, local_files_only=True)
        load_start = time.perf_counter()
        model = Qwen3_5ForConditionalGeneration.from_pretrained(
            args.checkpoint,
            local_files_only=True,
            torch_dtype=torch.bfloat16,
            device_map={"": 0},
            attn_implementation="eager",
        ).eval()
        report.update(model_loaded=True, load_seconds=time.perf_counter() - load_start)
        save()
        if args.request is not None:
            request = json.loads(args.request.read_bytes())
        else:
            content = [
                dict(
                    type="text",
                    text="Inspect the current view before making any motion. "
                    "Call the observation tool.",
                )
            ]
            if args.image is not None:
                from PIL import Image

                content.insert(0, dict(type="image", image=Image.open(args.image).convert("RGB")))
                report["image_sha256"] = sha(args.image)
            request = dict(
                messages=[dict(role="user", content=content)],
                tools=[
                    dict(
                        type="function",
                        function=dict(
                            name="observe",
                            description="Observe the current robot scene without moving.",
                            parameters=dict(
                                type="object", properties={}, additionalProperties=False
                            ),
                        ),
                    )
                ],
            )
        inputs = processor.apply_chat_template(
            request["messages"],
            tools=request.get("tools", []),
            enable_thinking=False,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        ).to(model.device)
        report["input_tokens"] = inputs["input_ids"].shape[-1]
        save()
        torch.cuda.synchronize()
        generation_started = time.perf_counter()
        with torch.inference_mode():
            output = model.generate(**inputs, max_new_tokens=args.max_new_tokens, do_sample=False)
        torch.cuda.synchronize()
        generation_seconds = time.perf_counter() - generation_started
        token_ids = output[0, inputs["input_ids"].shape[-1] :].tolist()
        text = processor.tokenizer.decode(token_ids, skip_special_tokens=True)
        (args.out / "raw_response.txt").write_text(text, encoding="utf-8")
        (args.out / "output_token_ids.json").write_text(json.dumps(token_ids), encoding="utf-8")
        report.update(
            generated=True,
            generation_seconds=generation_seconds,
            output_tokens=len(token_ids),
            full_probe_seconds=time.perf_counter() - started,
            peak_memory_allocated=torch.cuda.max_memory_allocated(),
            complete_tool_envelope_seen="<tool_call>" in text and "</tool_call>" in text,
            tool_not_executed=True,
        )
    except Exception as error:
        report.update(error_type=type(error).__name__, error=str(error))
        raise
    finally:
        save()
    print(json.dumps(report))


if __name__ == "__main__":
    main()
