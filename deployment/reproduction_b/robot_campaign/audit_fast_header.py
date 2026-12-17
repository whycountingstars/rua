import argparse
import hashlib
import json
import math
import struct
from pathlib import Path


def expected_shapes(config):
    text, vision = config["text_config"], config["vision_config"]
    result = {}

    def add(prefix, values):
        result.update({prefix + key: value for key, value in values.items()})

    hidden, intermediate = text["hidden_size"], text["intermediate_size"]
    key_dim = text["linear_num_key_heads"] * text["linear_key_head_dim"]
    value_dim = text["linear_num_value_heads"] * text["linear_value_head_dim"]
    add(
        "",
        {
            "lm_head.weight": [text["vocab_size"], hidden],
            "model.language_model.embed_tokens.weight": [text["vocab_size"], hidden],
            "model.language_model.norm.weight": [hidden],
        },
    )
    for index, kind in enumerate(text["layer_types"]):
        prefix = f"model.language_model.layers.{index}."
        add(
            prefix,
            {
                "input_layernorm.weight": [hidden],
                "post_attention_layernorm.weight": [hidden],
                "mlp.down_proj.weight": [hidden, intermediate],
                "mlp.gate_proj.weight": [intermediate, hidden],
                "mlp.up_proj.weight": [intermediate, hidden],
            },
        )
        if kind == "linear_attention":
            add(
                prefix + "linear_attn.",
                {
                    "A_log": [text["linear_num_value_heads"]],
                    "dt_bias": [text["linear_num_value_heads"]],
                    "conv1d.weight": [2 * key_dim + value_dim, 1, text["linear_conv_kernel_dim"]],
                    "in_proj_a.weight": [text["linear_num_value_heads"], hidden],
                    "in_proj_b.weight": [text["linear_num_value_heads"], hidden],
                    "in_proj_qkv.weight": [2 * key_dim + value_dim, hidden],
                    "in_proj_z.weight": [value_dim, hidden],
                    "norm.weight": [text["linear_value_head_dim"]],
                    "out_proj.weight": [hidden, value_dim],
                },
            )
        elif kind == "full_attention":
            attention = text["num_attention_heads"] * text["head_dim"]
            kv = text["num_key_value_heads"] * text["head_dim"]
            add(
                prefix + "self_attn.",
                {
                    "q_proj.weight": [2 * attention, hidden],
                    "k_proj.weight": [kv, hidden],
                    "v_proj.weight": [kv, hidden],
                    "o_proj.weight": [hidden, attention],
                    "q_norm.weight": [text["head_dim"]],
                    "k_norm.weight": [text["head_dim"]],
                },
            )
        else:
            raise ValueError("unsupported_layer_kind")
    dim, inner = vision["hidden_size"], vision["intermediate_size"]
    merged = dim * vision["spatial_merge_size"] ** 2
    for index in range(vision["depth"]):
        add(
            f"model.visual.blocks.{index}.",
            {
                "attn.proj.bias": [dim],
                "attn.proj.weight": [dim, dim],
                "attn.qkv.bias": [3 * dim],
                "attn.qkv.weight": [3 * dim, dim],
                "mlp.linear_fc1.bias": [inner],
                "mlp.linear_fc1.weight": [inner, dim],
                "mlp.linear_fc2.bias": [dim],
                "mlp.linear_fc2.weight": [dim, inner],
                "norm1.bias": [dim],
                "norm1.weight": [dim],
                "norm2.bias": [dim],
                "norm2.weight": [dim],
            },
        )
    add(
        "model.visual.",
        {
            "merger.linear_fc1.bias": [merged],
            "merger.linear_fc1.weight": [merged, merged],
            "merger.linear_fc2.bias": [vision["out_hidden_size"]],
            "merger.linear_fc2.weight": [vision["out_hidden_size"], merged],
            "merger.norm.bias": [dim],
            "merger.norm.weight": [dim],
            "patch_embed.proj.bias": [dim],
            "patch_embed.proj.weight": [
                dim,
                vision["in_channels"],
                vision["temporal_patch_size"],
                vision["patch_size"],
                vision["patch_size"],
            ],
            "pos_embed.weight": [vision["num_position_embeddings"], dim],
        },
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weight", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    with args.weight.open("rb") as handle:
        length = struct.unpack("<Q", handle.read(8))[0]
        if not 0 < length < 16 * 1024 * 1024:
            raise ValueError("invalid_safetensors_header_length")
        raw = handle.read(length)
        header = json.loads(raw)
        tensors = {name: value for name, value in header.items() if name != "__metadata__"}
        hashes = {}
        for name in ("lm_head.weight", "model.language_model.embed_tokens.weight"):
            begin, end = tensors[name]["data_offsets"]
            handle.seek(8 + length + begin)
            digest = hashlib.sha256()
            remaining = end - begin
            while remaining:
                data = handle.read(min(8 * 1024 * 1024, remaining))
                if not data:
                    raise EOFError("truncated_tensor")
                digest.update(data)
                remaining -= len(data)
            hashes[name] = digest.hexdigest()
    expected = expected_shapes(json.loads(args.config.read_bytes()))
    spans = sorted(value["data_offsets"] for value in tensors.values())
    result = dict(
        scope="static_Transformers5.3_shape_formulas_no_model_instantiation",
        header_sha256=hashlib.sha256(raw).hexdigest(),
        actual_tensors=len(tensors),
        expected_tensors=len(expected),
        missing=sorted(expected.keys() - tensors.keys()),
        unexpected=sorted(tensors.keys() - expected.keys()),
        mismatched=[
            dict(name=name, expected=shape, actual=tensors[name]["shape"])
            for name, shape in expected.items()
            if name in tensors and shape != tensors[name]["shape"]
        ],
        all_BF16=all(value["dtype"] == "BF16" for value in tensors.values()),
        byte_sizes_valid=all(
            math.prod(value["shape"]) * 2 == value["data_offsets"][1] - value["data_offsets"][0]
            for value in tensors.values()
        ),
        offsets_contiguous=spans[0][0] == 0
        and all(a[1] == b[0] for a, b in zip(spans, spans[1:], strict=False)),
        total_size_valid=args.weight.stat().st_size == 8 + length + spans[-1][1],
        tied_tensor_hashes=hashes,
        tied_tensors_identical=len(set(hashes.values())) == 1,
        full_file_sha="independently verified separately; this script does not rehash entire file",
    )
    (args.out / "review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
