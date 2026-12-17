import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
from adapters import adapter_state, attach, enable, restore
from PIL import Image
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
from validation import summarize_validation

CHECKPOINT = Path("/home/wangxiaoyu/rua/checkpoints/coder4b")
REVISION = "0f8014190d645392e9da2859f087e7b200849935"


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, default=str) + "\n")


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line]


def model_layout(run):
    layout = run / "model_layout"
    layout.mkdir()
    for path in CHECKPOINT.iterdir():
        if path.name not in {"model.safetensors", "model.safetensors.index.json"}:
            (layout / path.name).symlink_to(path)
    (layout / "model-main-00001.safetensors").symlink_to(CHECKPOINT / "model.safetensors")
    index = json.loads((CHECKPOINT / "model.safetensors.index.json").read_text())
    index["weight_map"] = {
        key: ("model-main-00001.safetensors" if value == "model.safetensors" else value)
        for key, value in index["weight_map"].items()
    }
    write(layout / "model.safetensors.index.json", index)
    return layout


def prefix(processor, root, row):
    path = root / row["image"]
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        if hashlib.sha256(np.asarray(rgb).tobytes()).hexdigest() != row["pixel_sha256"]:
            raise ValueError("Pilot image digest mismatch")
        parts = dict(
            image=dict(type="image", image=rgb.copy()), text=dict(type="text", text=row["prompt"])
        )
        order = row.get("message_order", "image_text").split("_")
        if sorted(order) != ["image", "text"]:
            raise ValueError("Unsupported image/text message order")
        content = [parts[key] for key in order]
    inputs = processor.apply_chat_template(
        [dict(role="user", content=content)],
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
        enable_thinking=False,
    )
    inputs.pop("mm_token_type_ids", None)
    return inputs


def supervised(processor, root, row):
    batch = prefix(processor, root, row)
    prefix_len = batch["input_ids"].shape[-1]
    answer = json.dumps(row["answer"], separators=(",", ":"))
    suffix = processor.tokenizer.encode(answer + "<|im_end|>", add_special_tokens=False)
    suffix = torch.tensor([suffix], dtype=torch.long)
    batch["input_ids"] = torch.cat([batch["input_ids"], suffix], dim=1)
    batch["attention_mask"] = torch.ones_like(batch["input_ids"])
    labels = batch["input_ids"].clone()
    labels[:, :prefix_len] = -100
    if not (labels != -100).any() or batch["input_ids"].shape[-1] > row.get(
        "max_input_tokens", 2048
    ):
        raise ValueError("Invalid supervised target or context")
    batch["labels"] = labels
    return batch, prefix_len


def predict(model, processor, data, records, out, stage, trained):
    enable(model, trained)
    model.eval()
    predictions = []
    for split in ("validation", "test"):
        for row in records[split]:
            batch = prefix(processor, data, row).to(model.device)
            count = batch["input_ids"].shape[-1]
            start = time.perf_counter()
            with torch.inference_mode():
                generated = model.generate(
                    **batch, do_sample=False, max_new_tokens=192, max_time=40
                )
            suffix = generated[0, count:]
            prediction = dict(
                sample_id=row["sample_id"],
                split=split,
                pixel_sha256=row["pixel_sha256"],
                selection=processor.tokenizer.decode(suffix, skip_special_tokens=True),
                latency_s=time.perf_counter() - start,
                usage=dict(prompt_tokens=count, completion_tokens=len(suffix)),
                output_limit_hit=len(suffix) >= 192,
            )
            predictions.append(prediction)
            with (out / f"predictions_{stage}.jsonl").open("a") as handle:
                handle.write(json.dumps(prediction) + "\n")
            print(
                json.dumps(
                    dict(
                        event="prediction",
                        stage=stage,
                        split=split,
                        done=len(predictions),
                        latency_s=prediction["latency_s"],
                    )
                ),
                flush=True,
            )
    return predictions


def loss(model, processor, root, records):
    model.eval()

    def evaluate_one(row):
        with torch.no_grad():
            batch, _ = supervised(processor, root, row)
            value = model(**batch.to(model.device), use_cache=False).loss
        return float(value)

    return summarize_validation(records, evaluate_one)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out, data = args.out, args.data
    out.mkdir(parents=True, exist_ok=False)
    plan = json.loads((data / "plan.json").read_text())
    records = {split: rows(data / (split + ".jsonl")) for split in ("train", "validation", "test")}
    random.seed(plan["seed"])
    np.random.seed(plan["seed"])
    torch.manual_seed(plan["seed"])
    torch.set_num_threads(4)
    result = dict(
        status="starting",
        scope="Bounded engineering LoRA pilot, not a deployable model",
        model_revision=REVISION,
        cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
        test_used_for_selection=False,
        base_weight_files_modified=False,
    )
    start = time.perf_counter()
    try:
        if not torch.cuda.is_available():
            raise RuntimeError("No CUDA GPU, do not fall back to CPU")
        processor = AutoProcessor.from_pretrained(
            CHECKPOINT,
            local_files_only=True,
            min_pixels=plan.get("image_min_pixels", plan.get("image_max_pixels", 256 * 256)),
            max_pixels=plan.get("image_max_pixels", 256 * 256),
        )
        model, loading = Qwen3_5ForConditionalGeneration.from_pretrained(
            model_layout(out),
            local_files_only=True,
            dtype=torch.bfloat16,
            device_map={"": "cuda:0"},
            attn_implementation="sdpa",
            output_loading_info=True,
        )
        missing = [k for k in loading["missing_keys"] if k != "lm_head.weight"]
        unexpected = [k for k in loading["unexpected_keys"] if not k.startswith("mtp.")]
        if missing or unexpected or loading.get("mismatched_keys") or loading.get("error_msgs"):
            raise RuntimeError(f"Checkpoint keys differ: {loading}")
        targets = attach(model, rank=8, alpha=16, last_layers=8)
        optimizer = torch.optim.AdamW(
            [p for p in model.parameters() if p.requires_grad],
            lr=plan["learning_rate"],
            weight_decay=0.01,
        )
        write(
            out / "adapter_config.json",
            dict(
                schema="rua.manual_lora.v1",
                targets=targets,
                rank=8,
                alpha=16,
                last_layers=8,
                base_revision=REVISION,
                trainable_parameters=sum(p.numel() for p in model.parameters() if p.requires_grad),
                total_parameters=sum(p.numel() for p in model.parameters()),
                format="manual LowRankLinear; use adapters.py restore, not a PEFT adapter",
            ),
        )
        if hasattr(model, "gradient_checkpointing_enable"):
            model.gradient_checkpointing_enable(
                gradient_checkpointing_kwargs={"use_reentrant": False}
            )
        predict(model, processor, data, records, out, "before", False)
        enable(model, True)
        before_loss = loss(model, processor, data, records["validation"])
        write(out / "validation_before.json", before_loss)
        optimizer.zero_grad(set_to_none=True)
        batch_order = list(records["train"])
        random.Random(plan["seed"]).shuffle(batch_order)
        log = []
        torch.cuda.reset_peak_memory_stats()
        for step in range(plan["optimizer_steps"]):
            model.train()
            losses, token_counts = [], []
            step_start = time.perf_counter()
            for micro in range(plan["gradient_accumulation"]):
                index = (step * plan["gradient_accumulation"] + micro) % len(batch_order)
                batch, prefix_tokens = supervised(processor, data, batch_order[index])
                value = model(**batch.to(model.device), use_cache=False).loss
                if not torch.isfinite(value):
                    raise RuntimeError("Nonfinite loss")
                (value / plan["gradient_accumulation"]).backward()
                losses.append(float(value.detach()))
                token_counts.append(
                    dict(
                        input=batch["input_ids"].shape[-1],
                        supervised=batch["input_ids"].shape[-1] - prefix_tokens,
                    )
                )
            grad = torch.nn.utils.clip_grad_norm_(
                [p for p in model.parameters() if p.requires_grad], 1.0
            )
            if not torch.isfinite(grad):
                raise RuntimeError("Nonfinite gradient")
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            record = dict(
                step=step + 1,
                loss=float(np.mean(losses)),
                grad_norm=float(grad),
                tokens=token_counts,
                wall_s=time.perf_counter() - step_start,
                peak_allocated_mib=torch.cuda.max_memory_allocated() / 2**20,
            )
            log.append(record)
            with (out / "training.jsonl").open("a") as handle:
                handle.write(json.dumps(record) + "\n")
            print(json.dumps(dict(event="train", **record)), flush=True)
            if step in (0, 7, 31, 63):
                torch.save(adapter_state(model), out / f"adapter_step_{step + 1:03}.pt")
        torch.save(adapter_state(model), out / "adapter_final.pt")
        after_loss = loss(model, processor, data, records["validation"])
        write(out / "validation_after.json", after_loss)
        predict(model, processor, data, records, out, "after", True)
        snapshot = adapter_state(model)
        restore(model, torch.load(out / "adapter_final.pt", map_location="cpu", weights_only=True))
        restored = adapter_state(model)
        if any(not torch.equal(snapshot[k], restored[k]) for k in snapshot):
            raise RuntimeError("Adapter reload roundtrip failed")
        result.update(
            status="passed",
            optimizer_steps=len(log),
            validation_loss_before=before_loss["mean_example_loss"],
            validation_loss_after=after_loss["mean_example_loss"],
            validation_loss_scope="All validation examples, with per-class reports",
            train_loss_first=log[0]["loss"],
            train_loss_last=log[-1]["loss"],
            peak_allocated_mib=torch.cuda.max_memory_allocated() / 2**20,
            adapter_reload_verified=True,
            deployment_ready=False,
            adapter_sha256=hashlib.sha256((out / "adapter_final.pt").read_bytes()).hexdigest(),
        )
    except Exception as exc:
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        result["wall_s"] = time.perf_counter() - start
        write(out / "result.json", result)
        print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
