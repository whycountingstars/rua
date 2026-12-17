import json
from pathlib import Path

import torch
from PIL import Image
from transformers import Qwen3_5ForConditionalGeneration

CHECKPOINT = Path("/home/wangxiaoyu/rua/checkpoints/coder4b")


def load_model(out):
    layout = out / "model_layout"
    layout.mkdir()
    for path in CHECKPOINT.iterdir():
        if path.name not in {"model.safetensors", "model.safetensors.index.json"}:
            (layout / path.name).symlink_to(path)
    (layout / "model-main.safetensors").symlink_to(CHECKPOINT / "model.safetensors")
    index = json.loads((CHECKPOINT / "model.safetensors.index.json").read_text())
    index["weight_map"] = {
        k: "model-main.safetensors" if v == "model.safetensors" else v
        for k, v in index["weight_map"].items()
    }
    (layout / "model.safetensors.index.json").write_text(json.dumps(index))
    model, info = Qwen3_5ForConditionalGeneration.from_pretrained(
        layout,
        local_files_only=True,
        dtype=torch.bfloat16,
        device_map={"": "cuda:0"},
        attn_implementation="sdpa",
        output_loading_info=True,
    )
    missing = [k for k in info["missing_keys"] if k != "lm_head.weight"]
    unexpected = [k for k in info["unexpected_keys"] if not k.startswith("mtp.")]
    if missing or unexpected or info.get("mismatched_keys") or info.get("error_msgs"):
        raise RuntimeError(f"Unexpected checkpoint loading: {info}")
    model.requires_grad_(False).eval()
    return model


def encode(model, processor, path, query):
    with Image.open(path) as image:
        content = [
            dict(
                type="text",
                text="Locate the visible " + query + ". If absent or occluded, abstain.",
            ),
            dict(type="image", image=image.convert("RGB").copy()),
        ]
    batch = processor.apply_chat_template(
        [dict(role="user", content=content)],
        tokenize=True,
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
        enable_thinking=False,
    )
    batch.pop("mm_token_type_ids", None)
    ids = batch["input_ids"][0].to("cuda")
    grid = batch["image_grid_thw"][0]
    height, width = int(grid[1]) // 2, int(grid[2]) // 2
    with torch.inference_mode():
        output = model.model(
            **batch.to("cuda"), use_cache=False, return_dict=True
        ).last_hidden_state[0]
    features = output[ids == model.config.image_token_id]
    if len(features) != height * width:
        raise ValueError("Image token grid mismatch")
    return features.detach().clone(), output[-1].detach().clone(), height, width
